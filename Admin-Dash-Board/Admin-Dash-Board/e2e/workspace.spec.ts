import { expect, test, Page } from "@playwright/test";
import { AxeBuilder } from "@axe-core/playwright";
import { randomUUID } from "node:crypto";
const btn = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });
const login = "qa-" + randomUUID().slice(0, 10),
  password = randomUUID();
const school =
  "Student,Subject,Score,Attendance\nA,Math,90,96%\nB,Math,70,85%\nC,Art,50,94%\nD,Art,,81%\n";
const stock = "SKU,Category,Units\n001,X,10\n002,Y,6\n003,X,3\n";
async function upload(p: Page, name: string, data: string) {
  await p
    .locator("input[type=file]")
    .setInputFiles({ name, mimeType: "text/csv", buffer: Buffer.from(data) });
  await p
    .locator("dialog")
    .getByRole("button", { name: "Import file" })
    .click();
}
async function check(p: Page) {
  const report = await new AxeBuilder({ page: p })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(
    report.violations.map((v) => [v.id, v.nodes.map((n) => n.target)]),
  ).toEqual([]);
  expect(
    await p.evaluate(() => document.body.scrollWidth <= window.innerWidth),
  ).toBe(true);
}
async function shot(p: Page, name: string) {
  if (process.env.ARTHA_SHOTS)
    await p.screenshot({ path: process.env.ARTHA_SHOTS + "/" + name + ".png" });
}
for (const width of [1440, 820, 390]) {
  test(
    "Sample, question, table, export, preview and keyboard at " + width,
    async ({ page: p }) => {
      const errors: string[] = [];
      p.on("pageerror", (e) => errors.push(e.message));
      await p.setViewportSize({ width, height: width === 390 ? 844 : 900 });
      await p.goto("/chat");
      await expect(p.locator("h1")).toHaveText("Total Revenue by month");
      await expect(p.locator(".coverage")).toContainText("2025-06-24");
      await p.locator(".trend").focus();
      await p.keyboard.press("ArrowRight");
      await expect(p.locator(".tip")).toContainText("2,630,226,313");
      await p.keyboard.press("Escape");
      await check(p);
      await btn(p, "Result table").click();
      await expect(p.locator("tbody tr")).toHaveCount(12);
      await expect(p.locator("tbody tr").last()).toContainText("906,477,811");
      await btn(p, "Bar chart").click();
      await expect(p.locator(".bar")).toHaveCount(12);
      if (width < 1000) await btn(p, "Ask").click();
      await btn(p, "Total Revenue by Campaign Type").click();
      await expect(p.locator("h1")).toHaveText(
        "Total Revenue by Campaign Type",
      );
      await expect(p.locator(".bar").first()).toContainText("5,769,064,044");
      await btn(p, "Export").click();
      const download = p.waitForEvent("download");
      await btn(p, "Results · CSV").click();
      const file = await download;
      expect(
        (await (await file.createReadStream()).toArray()).join(""),
      ).toContain('Influencer",5769064044');
      await btn(p, "Add to report").click();
      await btn(p, "In report").click();
      await expect(p.locator(".report tbody tr")).toHaveCount(5);
      await btn(p, "Data").click();
      await expect(p.locator("tbody tr")).toHaveCount(25);
      await btn(p, "Next page").click();
      await expect(p.locator(".paging")).toContainText("26–50");
      await check(p);
      await btn(p, "Schema").click();
      await expect(p.locator("tbody tr")).toHaveCount(16);
      await p.keyboard.press("Control+k");
      await p.getByLabel("Search commands").fill("ledger");
      await p.keyboard.press("Tab");
      await p.keyboard.press("Enter");
      await expect(p.locator("h1")).toHaveText(
        "Total Revenue by Campaign Type",
      );
      expect(errors).toEqual([]);
    },
  );
}
test("Local identity, saved analysis, schema revisions, dataset isolation and sign out", async ({
  page: p,
}) => {
  await p.setViewportSize({ width: 1440, height: 900 });
  await p.goto("/chat");
  await btn(p, "Import CSV or Excel").click();
  await btn(p, "Create account").click();
  await check(p);
  await shot(p, "account");
  await p.getByLabel("Username").fill(login);
  await p.getByLabel("Password", { exact: true }).fill(password);
  await btn(p, "Create account").click();
  await btn(p, "Continue").click();
  await upload(p, "school.csv", school);
  await expect(p.locator("h1")).toHaveText("Average Score by Subject");
  await shot(p, "school");
  await expect(p.locator(".bars")).toContainText("Math80");
  await expect(p.locator("body")).not.toContainText("Revenue");
  const ask = p.getByRole("textbox", { name: "Ask about this dataset" });
  await ask.fill("average score by subject");
  await ask.press("Enter");
  await expect(p.locator(".turn .link")).toHaveCount(1);
  await ask.fill("where score > 60");
  await ask.press("Enter");
  await expect(p.locator(".bar")).toHaveCount(1);
  await expect(p.locator(".bar")).toContainText("Math80");
  await shot(p, "education");
  await btn(p, "Save analysis").click();
  await p
    .locator("dialog")
    .getByRole("button", { name: "Save analysis" })
    .click();
  await expect(p.getByText("Analysis saved.")).toBeVisible();
  await p.keyboard.press("Escape");
  await p.reload();
  await btn(p, "Saved").click();
  await p.locator("dialog .entry").click();
  await expect(p.locator(".bar")).toHaveCount(1);
  await btn(p, "Edit analysis").click();
  await p
    .getByRole("combobox", { name: "Calculation", exact: true })
    .selectOption("max");
  await btn(p, "Run analysis").click();
  await expect(p.locator(".bar")).toContainText("Math90");
  await btn(p, "Schema").click();
  await check(p);
  await btn(p, "View 1 missing Score").click();
  await expect(p.locator("tbody tr")).toHaveCount(1);
  await expect(p.locator("tbody")).toContainText("Missing");
  await btn(p, "Schema").click();
  await btn(p, "Student").click();
  await p.getByLabel("Change role in a new copy").selectOption("identifier");
  await btn(p, "Create revised dataset").click();
  await expect(p.locator(".dataset")).toContainText("revised");
  await btn(p, "Import CSV or Excel").click();
  await p
    .locator("input[type=file]")
    .setInputFiles({
      name: "bad.csv",
      mimeType: "text/csv",
      buffer: Buffer.from("header\n"),
    });
  await expect(btn(p, "Import file")).toBeDisabled();
  await expect(p.getByRole("alert")).toBeVisible();
  await upload(p, "stock.csv", stock);
  await expect(p.locator(".bar").first()).toContainText("X13");
  await expect(p.locator("body")).not.toContainText("Subject");
  await ask.fill("Total revenue");
  await ask.press("Enter");
  await expect(p.locator(".turn").last()).toContainText(
    "Choose a precise calculation",
  );
  await p.locator(".dataset").click();
  await p
    .locator("dialog .entry")
    .filter({ hasText: "school.csv" })
    .filter({ hasNotText: "revised" })
    .click();
  await expect(p.locator(".turn")).toHaveCount(0);
  await expect(p.locator("h1")).toHaveText("Average Score by Subject");
  await shot(p, "school");
  await btn(p, "Data").click();
  await p.getByLabel("Search rows").fill("Math");
  await expect(p.locator("tbody tr")).toHaveCount(2);
  await shot(p, "preview");
  await p.locator(".avatar").click();
  await btn(p, "Sign out").click();
  await expect(p.locator("h1")).toHaveText("Total Revenue by month");
  await expect(p.locator("body")).not.toContainText("school.csv");
  await btn(p, "Sign in").click();
  await p.getByLabel("Username").fill(login);
  await p.getByLabel("Password", { exact: true }).fill(password);
  await p.locator("dialog").getByRole("button", { name: "Sign in" }).click();
  await p.locator(".avatar").waitFor();
  await p.locator(".dataset").click();
  await btn(p, "Delete stock.csv").click();
  await btn(p, "Delete permanently").click();
  await p.locator(".dataset").click();
  await expect(p.locator("dialog")).not.toContainText("stock.csv");
});
test("Switch public examples and rerun an in-memory bookmark", async ({
  page: p,
}) => {
  await p.goto("/chat");
  await expect(p.locator("h1")).toBeVisible();
  if ((await btn(p, "Import CSV or Excel").count()) > 0) {
    await expect(btn(p, "Sign in")).toBeVisible();
    return;
  }
  await expect(p.locator("h1")).toHaveText("Total Revenue by month");
  await p.locator(".dataset").click();
  await p
    .locator("dialog .entry")
    .filter({ hasText: "Student performance" })
    .click();
  await expect(p.locator("h1")).toHaveText("Average Score by Subject");
  await expect(p.locator("body")).not.toContainText("Revenue");
  await btn(p, "Save analysis").click();
  await p
    .locator("dialog")
    .getByRole("button", { name: "Save analysis" })
    .click();
  await p.locator("dialog .entry").click();
  await expect(p.locator(".bar")).toHaveCount(4);
  await p.locator(".dataset").click();
  await p
    .locator("dialog .entry")
    .filter({ hasText: "Warehouse inventory" })
    .click();
  await expect(p.locator("h1")).toContainText("Units");
  await expect(p.locator("body")).not.toContainText("Subject");
  await btn(p, "Saved").click();
  await expect(p.locator("dialog")).toContainText("No saved analyses");
});
test("Two private browsers isolate data, conversation, saved plans and CSV exports", async ({
  browser,
}) => {
  const pages = await Promise.all([browser.newPage(), browser.newPage()]);
  const fixtures = [
    {
      name: "education.csv",
      csv: school,
      question: "Average Score by Subject",
      marker: "Math",
    },
    {
      name: "inventory.csv",
      csv: stock,
      question: "Total Units by Category",
      marker: '"X",13',
    },
  ];
  try {
    const ids = await Promise.all(
      pages.map(async (p, i) => {
        const fixture = fixtures[i];
        await p.goto("/chat");
        await btn(p, "Import CSV or Excel").click();
        await btn(p, "Create account").click();
        await p.getByLabel("Username").fill("qa-" + randomUUID().slice(0, 10));
        await p.getByLabel("Password", { exact: true }).fill(randomUUID());
        await btn(p, "Create account").click();
        await btn(p, "Continue").click();
        await upload(p, fixture.name, fixture.csv);
        await expect(p.locator(".bars")).toBeVisible();
        const ask = p.getByRole("textbox", { name: "Ask about this dataset" });
        await ask.fill(fixture.question);
        await ask.press("Enter");
        await expect(p.locator(".turn .link")).toHaveCount(1);
        await btn(p, "Save analysis").click();
        await p
          .locator("dialog")
          .getByRole("button", { name: "Save analysis" })
          .click();
        await expect(p.getByText("Analysis saved.")).toBeVisible();
        await p.keyboard.press("Escape");
        const entries = await (await p.request.get("/api/datasets")).json();
        expect(entries).toHaveLength(2);
        return entries.find(
          (entry: { name: string }) => entry.name === fixture.name,
        ).id;
      }),
    );
    for (const [i, p] of pages.entries()) {
      const other = fixtures[1 - i];
      await p.locator(".dataset").click();
      await expect(p.locator("dialog")).toContainText(fixtures[i].name);
      await expect(p.locator("dialog")).not.toContainText(other.name);
      await p.keyboard.press("Escape");
      await expect(p.locator("body")).not.toContainText(other.question);
      const path = "/api/datasets/" + ids[1 - i];
      for (const suffix of ["", "/preview", "/saved"])
        expect((await p.request.get(path + suffix)).status()).toBe(404);
      const response = await p.request.post(path + "/analyze", {
        headers: { "X-Artha": "1", Origin: new URL(p.url()).origin },
        data: { question: other.question },
      });
      expect(response.status()).toBe(404);
      await btn(p, "Export").click();
      const download = p.waitForEvent("download");
      await btn(p, "Results · CSV").click();
      const csv = (
        await (await (await download).createReadStream()).toArray()
      ).join("");
      expect(csv).toContain(fixtures[i].marker);
      expect(csv).not.toContain(other.marker);
    }
  } finally {
    await Promise.all(pages.map((p) => p.context().close()));
  }
});
