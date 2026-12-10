from backend.tests.coverage.helpers import HEADERS, expectation, upload

BASE = '/api/coverage/v1'


def test_no_expectations_is_unknown_not_missing(client):
    result = client.get(BASE + '/periods').json()
    assert result['expectations_configured'] is False
    assert result['coverage_percentage'] is None and result['items'] == []


def test_explicit_calendar_generates_only_expected_missing_periods(client):
    response = client.post(BASE + '/expectations', json=expectation(), headers=HEADERS)
    assert response.status_code == 200
    result = client.get(BASE + '/periods').json()
    assert result['total'] == 3
    assert [item['overall'] for item in result['items']] == ['missing'] * 3
    assert result['items'][0]['missing_requirements'] == ['csv:transactions', 'screening:prediction']
    assert result['coverage_percentage'] == 0
    assert client.post(BASE + '/expectations', json=expectation(), headers=HEADERS).json() == response.json()


def test_upload_alone_never_completes_screening(client):
    client.post(BASE + '/expectations', json=expectation(), headers=HEADERS)
    document_id = 'csv:' + upload(client).json()['job_id']
    client.post(BASE + '/associations', json={'document_id': document_id, 'entity': 'Demo',
                'source': 'transactions', 'period_start': '2026-01-01T00:00:00Z',
                'period_end': '2026-02-01T00:00:00Z'}, headers=HEADERS)
    period = client.get(BASE + '/periods').json()['items'][0]
    assert period['availability'] == 'complete'
    assert period['processing'] == 'pending'
    assert period['screening'] != 'complete' and period['overall'] != 'complete'


def test_calendar_validation_and_grouping(client):
    assert client.post(BASE + '/expectations', json=expectation(period_start='2026-01-02T00:00:00Z'), headers=HEADERS).status_code == 422
    assert client.post(BASE + '/expectations', json=expectation(required_sources=[]), headers=HEADERS).status_code == 422
    client.post(BASE + '/expectations', json=expectation(), headers=HEADERS)
    periods = client.get(BASE + '/periods?frequency=quarterly').json()
    assert periods['total'] == 1 and periods['items'][0]['overall'] == 'missing'


def test_gaps_only_filter_is_applied_before_pagination_and_export(client):
    client.post(BASE + '/expectations', json=expectation(), headers=HEADERS)
    page = client.get(BASE + '/periods?gaps_only=true&limit=1&offset=1').json()
    assert page['total'] == 3 and len(page['items']) == 1
    response = client.get(BASE + '/periods.csv?gaps_only=true')
    assert response.status_code == 200 and len(response.text.splitlines()) == 4
    assert client.get(BASE + '/periods?gaps_only=maybe').status_code == 422
