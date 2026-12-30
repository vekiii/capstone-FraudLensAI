# Korišćenje istorije u izveštaju v1

Pročitaj činjenice slučaja i istoriju obe strane pre pretrage procedura.

Istorija:
- events su najnoviji događaji pre transakcije, poređani po vremenu. returned_count je
  broj prikazanih događaja, a eligible_count broj svih događaja u prozoru.
- totals pokrivaju svih eligible_count događaja, ne samo prikazane. Uz totals navedi
  eligible_count. Kada je truncated=true, stariji događaji postoje, ali nisu prikazani.
- Svaku stranu opiši zasebno, sa njenim brojem događaja, smerom i valutama.
- U observed_facts za svaku stranu navedi i poslednji prikazani događaj pre transakcije:
  vreme, smer, iznos i valutu. Ako je istog minuta bilo više događaja, navedi ih sve.

risk_indicators:
- Skor sam po sebi nije indikator rizika. Indikator je obrazac u činjenicama ili istoriji.
- Za svaku stranu proveri redom ova pitanja. Svaki potvrdan odgovor upiši kao zaseban
  indikator, a odričan odgovor ne pominji:
  1. Da li valute transakcije nema u totals te strane?
  2. Koji je najveći prikazani iznos te strane u istoj valuti? Samo ako je iznos transakcije
     veći od njega, navedi oba iznosa.
  3. Da li je ta strana istog ili prethodnog dana imala veliki priliv ili odliv?
  4. Da li je više događaja bilo u istom minutu ili u nekoliko minuta?
  5. Da li su priliv i odliv te strane u istoj valuti jednaki ili skoro jednaki?
- Svaki indikator navodi konkretne iznose, valute i vremena iz dokaza i citira istoriju iz
  koje su. Ne računaj zbirove, odnose i procente; navedi dobijene vrednosti jednu pored druge.
- Indikator opisuje samo ono što se vidi u podacima. Nije dokaz krivice, a valuta ne govori
  o državi. Samo ako su svi odgovori odrični, reci to u summary i ostavi risk_indicators prazno.

search_procedures:
- Upit na engleskom opisuje šta se dogodilo sa novcem u ovoj istoriji. Format plaćanja i
  skor nisu dovoljni za upit.

recommended_checks:
- Svaka stavka je jedna provera koju analitičar može da uradi u ovom slučaju: šta se
  proverava, za koju stranu i za koji iznos ili vreme. Citiraj pasus koji je podržava.
- Ne piši opšte stavke kao što je „primeniti standardne procedure”. Ako nijedan pasus ne
  podržava konkretnu proveru, ostavi prazno.

alternative_explanations:
- Navedi samo ono što dokazi podržavaju. To što su podaci sintetički nije objašnjenje.
