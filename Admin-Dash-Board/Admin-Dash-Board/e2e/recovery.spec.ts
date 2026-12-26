import { test, expect, Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { execFileSync } from "node:child_process";
import { AxeBuilder } from "@axe-core/playwright";

const button = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });
const ask = async (p: Page, q: string) => {
  const box = p.getByRole("textbox", { name: "Ask about this dataset" });
  await box.fill(q);
  await box.press("Enter");
  await expect(p.locator(".turn").last().locator(".query")).toHaveText(q);
  await expect(p.locator(".turn").last()).not.toContainText("Calculating…");
};
const shot = async (p: Page, name: string) => {
  if (process.env.ARTHA_SHOTS)
    await p.screenshot({ path: process.env.ARTHA_SHOTS + "/" + name + ".png" });
};
test("Journey through the homepage, Lens, dashboard, scenario, forecast and report", async ({
  page: p,
}) => {
  await p.goto("/");
  await expect(p.locator(".slice")).toHaveCount(12);
  await expect(p.locator(".canvas")).toHaveCount(0);
  const issues = await new AxeBuilder({ page: p })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
    .analyze();
  expect(issues.violations.map((x) => x.id)).toEqual([]);
  await button(p, "Explore sample").click();
  await expect(p.locator(".trend")).toBeVisible();
  await ask(p, "Total Revenue by Campaign Type then top 3 only");
  await expect(p.locator(".bar")).toHaveCount(3);
  await ask(p, "Full analysis");
  await expect(p.locator(".boardPlot")).toHaveCount(3);
  await p.locator(".detect summary").click();
  await expect(p.locator(".detect")).toContainText("3,156");
  await ask(p, "What if Revenue increases by 10%");
  await expect(p.locator(".metrics")).toContainText("31,522,000,710.2");
  await ask(p, "Forecast Revenue");
  await expect(p.locator("figure")).toBeVisible();
  await expect(p.locator(".lab tbody tr")).toHaveCount(5);
  await ask(p, "Executive report");
  await expect(p.locator(".summary")).toContainText("Recommendations");
  const file = p.waitForEvent("download");
  await button(p, "Download report").click();
  const exported = (
    await (await (await file).createReadStream()).toArray()
  ).join("");
  expect(exported).toContain("28,656,364,282");
  expect(exported).toContain("2025-06-24");
  expect(exported).not.toContain("<script");
});
for (const [topic, metric, group] of [
  ["education", "Score", "Subject"],
  ["logistics", "Units", "Depot"],
  ["energy", "Power", "Site"],
]) {
  test("Private complete journey for " + topic, async ({ page: p }) => {
    await p.goto("/");
    await button(p, "Import your data").click();
    await button(p, "Create account").click();
    await p.getByLabel("Username").fill("qa-" + randomUUID().slice(0, 9));
    await p.getByLabel("Password", { exact: true }).fill(randomUUID());
    await button(p, "Create account").click();
    await button(p, "Continue").click();
    const rows = [
      "Date," + group + "," + metric,
      ...Array.from(
        { length: 24 },
        (_, i) =>
          "2026-03-" +
          String(i + 1).padStart(2, "0") +
          "," +
          (i % 2 ? "North" : "South") +
          "," +
          (10 + 2 * i),
      ),
    ];
    const xlsx = topic === "logistics";
    const buffer = xlsx
      ? execFileSync(
          process.env.ARTHA_TEST_PYTHON || "python",
          [
            "-c",
            `import sys,io,csv,openpyxl
w=openpyxl.Workbook()
for i,r in enumerate(csv.reader(sys.stdin)):
    w.active.append(r if not i else [r[0],r[1],int(r[2])])
b=io.BytesIO()
w.save(b)
sys.stdout.buffer.write(b.getvalue())`,
          ],
          { input: rows.join("\n") },
        )
      : Buffer.from(rows.join("\n"));
    if (topic === "education") {
      const dataTransfer = await p.evaluateHandle((text) => {
        const data = new DataTransfer();
        data.items.add(new File([text], "education.csv", { type: "text/csv" }));
        return data;
      }, rows.join("\n"));
      await p.locator(".drop").dispatchEvent("drop", { dataTransfer });
    } else
      await p
        .locator("input[type=file]")
        .setInputFiles({
          name: topic + (xlsx ? ".xlsx" : ".csv"),
          mimeType: xlsx
            ? "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            : "text/csv",
          buffer,
        });
    await expect(p.locator(".preflight")).toContainText("24 rows");
    await expect(p.locator(".preflight")).toContainText("measure");
    await shot(p, topic + "-import");
    await button(p, "Import file").click();
    await expect(p.locator(".dataset")).toContainText(topic);
    await button(p, "Schema").click();
    await expect(p.locator("tbody")).toContainText(metric);
    await ask(p, "Average " + metric + " by " + group);
    await expect(p.locator(".bars")).toContainText("North34");
    await ask(p, "only North");
    await expect(p.locator(".bar")).toHaveCount(1);
    await ask(p, "clear filters");
    await ask(p, "Full analysis");
    await expect(p.locator(".metrics")).toContainText("24");
    await expect(p.locator(".canvas")).not.toContainText("Revenue");
    await button(p, "Forecast").click();
    await expect(p.locator(".lab tbody tr").first()).toContainText(
      "2026-03-25",
    );
    await expect(p.locator(".lab tbody tr").first()).toContainText("58");
    await expect(p.locator(".lab")).toContainText("Mean absolute error 0");
    await button(p, "Conversation history").click();
    await expect(p.locator(".historyItem").first()).toContainText(
      "Full analysis",
    );
    await p.keyboard.press("Escape");
    await button(p, "Report").click();
    const file = p.waitForEvent("download");
    await button(p, "Download report").click();
    const pdf = (await (await (await file).createReadStream()).toArray()).join(
      "",
    );
    expect(pdf).toContain(metric);
    expect(pdf).not.toContain("Revenue");
  });
}
