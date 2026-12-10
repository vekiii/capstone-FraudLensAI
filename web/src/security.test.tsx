import { readFile } from "node:fs/promises";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CsvPipelineApiError, uploadCsv } from "./csv-pipeline/api";
import { LivePage } from "./pages/Live";
import { mountSimulation, type SimulationClient } from "./simulation";
import { SiteDataContext, loadShowcaseData } from "./site-data";

afterEach(() => {
  vi.unstubAllGlobals();
  document.body.replaceChildren();
});

describe("showcase security boundary", () => {
  it("declares a restrictive CSP on the sole browser entry point", async () => {
    const showcase = await readFile("index.html", "utf8");

    for (const html of [showcase]) {
      expect(html).toContain('http-equiv="Content-Security-Policy"');
      expect(html).toContain("default-src 'self'");
      expect(html).toContain("object-src 'none'");
      expect(html).toContain("base-uri 'none'");
      expect(html).toContain("form-action 'none'");
      expect(html).not.toContain("'unsafe-inline'");
      expect(html).not.toContain("'unsafe-eval'");
    }
  });

  it("escapes malicious Unicode sample content instead of creating DOM markup", async () => {
    const payload = `<img src=x onerror="alert('Ω')">`;
    const data = await loadShowcaseData(async (path) => {
      const name = String(path).split("/").pop();
      const body = await readFile(`public/data/${name}`, "utf8");
      const parsed = JSON.parse(body);
      if (name === "samples.json") {
        parsed.samples[0].title = payload;
        parsed.samples[0].status = "\u0000duplicate synthetic state";
      }
      return new Response(JSON.stringify(parsed), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    });

    const html = renderToStaticMarkup(
      <SiteDataContext.Provider value={data}>
        <MemoryRouter><LivePage /></MemoryRouter>
      </SiteDataContext.Provider>,
    );

    expect(html).not.toContain(payload);
    expect(html).not.toContain("<img src=x");
    expect(html).toContain("&lt;img");
    expect(html).toContain("Ω");
  });

  it("rejects disguised, non-CSV, empty, and oversized CSV uploads before fetch", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const disguisedExe = new File(["MZ"], "transactions.csv", { type: "application/x-msdownload" });
    await expect(uploadCsv(disguisedExe)).rejects.toThrow(CsvPipelineApiError);

    const wrongExt = new File(["a,b\n1,2\n"], "payload.txt", { type: "text/csv" });
    await expect(uploadCsv(wrongExt)).rejects.toThrow(CsvPipelineApiError);

    const emptyCsv = new File([], "empty.csv", { type: "text/csv" });
    await expect(uploadCsv(emptyCsv)).rejects.toThrow(CsvPipelineApiError);

    const oversized = new File(["a"], "huge.csv", { type: "text/csv" });
    Object.defineProperty(oversized, "size", { value: 10 * 1024 * 1024 + 1 });
    await expect(uploadCsv(oversized)).rejects.toThrow(CsvPipelineApiError);

    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("rejects oversized simulation recipe files before reading or comparing", async () => {
    const root = document.createElement("div");
    document.body.append(root);
    const compare = vi.fn();
    const client: SimulationClient = {
      listScenarios: async () => ({ contract_version: 1, items: [] }),
      compare,
    };
    const dispose = mountSimulation(root, client);
    await new Promise((resolve) => setTimeout(resolve, 10));

    const input = root.querySelector<HTMLInputElement>('input[name="simulation_recipe"]')!;
    const huge = new File(["{}"], "recipe.json", { type: "application/json" });
    Object.defineProperty(huge, "size", { value: 64 * 1024 + 1 });
    const textSpy = vi.fn(async () => "{}");
    Object.defineProperty(huge, "text", { value: textSpy });
    Object.defineProperty(input, "files", { configurable: true, value: [huge] });
    input.dispatchEvent(new Event("change", { bubbles: true }));
    await new Promise((resolve) => setTimeout(resolve, 10));

    expect(textSpy).not.toHaveBeenCalled();
    expect(compare).not.toHaveBeenCalled();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain("Recept nije ispravan");
    dispose();
  });
});
