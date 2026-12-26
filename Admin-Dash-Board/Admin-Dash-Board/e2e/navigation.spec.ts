import { test, expect, Page } from "@playwright/test";
import { AxeBuilder } from "@axe-core/playwright";
const btn = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });
const widths = [390, 768, 1440];
async function layout(p: Page) {
  expect(
    await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
  ).toBeTruthy();
  const checks = await new AxeBuilder({ page: p })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(checks.violations.map((x) => [x.id, x.nodes[0].target])).toEqual([]);
}
for (const width of widths)
  test("Navigation, history and layout " + width, async ({ page: p }) => {
    await p.setViewportSize({ width, height: width === 390 ? 844 : 930 });
    await p.goto("/");
    await expect(p.locator(".slice")).toHaveCount(12);
    await layout(p);
    await btn(p, "Explore sample").focus();
    await p.keyboard.press("Enter");
    await expect(p).toHaveURL(/\/chat$/);
    await expect(p.locator(".trend")).toBeVisible();
    await expect(btn(p, "Ask")).toBeInViewport();
    await btn(p, "Board").click();
    await expect(p.locator(".metrics")).toBeVisible();
    await layout(p);
    await btn(p, "Schema").click();
    await expect(p).toHaveURL(/\/schema$/);
    await p.reload();
    await expect(p.locator("tbody tr")).toHaveCount(16);
    await p.goBack();
    await expect(p.locator(".metrics")).toBeVisible();
    await p.goForward();
    await expect(p.locator("tbody tr")).toHaveCount(16);
    await p.goto("/forecast");
    await expect(p.locator("figure")).toBeVisible();
    await layout(p);
    await p.goto("/report");
    await expect(p.locator(".summary")).toBeVisible();
    await expect(p.locator(".summary")).not.toContainText("\uFFFD");
    await layout(p);
    await p.locator(".brand").click();
    await expect(p.locator(".intro")).toBeVisible();
  });
test("Sample server rejects writes and discards a delayed result across A B A", async ({
  page: p,
}) => {
  await p.goto("/");
  const session = await (await p.request.get("/api/session")).json();
  test.skip(session.enabled, "Runs with the sample-only server");
  await btn(p, "Student performance").click();
  await expect(p.locator(".slice")).toHaveCount(4);
  await btn(p, "Inspect calculation").click();
  await expect(p.locator("h1")).toHaveText("Average Score by Subject");
  let release!: () => void;
  const hold = new Promise<void>((r) => (release = r));
  let reached!: () => void;
  const requested = new Promise<void>((r) => (reached = r));
  await p.route("**/school/lens", async (route) => {
    const result = await route.fetch();
    reached();
    await hold;
    await route.fulfill({ response: result }).catch(() => {});
  });
  const q = p.getByRole("textbox", { name: "Ask about this dataset" });
  await q.fill("Average Attendance by Subject");
  await q.press("Enter");
  await requested;
  await p.locator(".dataset").click();
  await p
    .locator("dialog .entry")
    .filter({ hasText: "Warehouse inventory" })
    .click();
  await expect(p.locator("h1")).toContainText("Units");
  release();
  await btn(p, "Schema").click();
  await expect(p.locator("tbody")).toContainText("Warehouse");
  await expect(p.locator("body")).not.toContainText("Attendance");
  await expect(p.locator(".turn")).toHaveCount(0);
  await p.reload();
  await expect(p.locator("tbody")).toContainText("Warehouse");
  await p.locator(".dataset").click();
  await p
    .locator("dialog .entry")
    .filter({ hasText: "Student performance" })
    .click();
  await expect(p.locator("h1")).toHaveText("Average Score by Subject");
  await expect(p.locator(".turn")).toHaveCount(0);
  await expect(p.locator("body")).not.toContainText("Warehouse");
  await p.goto("/upload");
  await expect(p.locator("dialog")).toBeVisible();
  await expect(p.locator("input[type=file]")).toHaveCount(0);
  for (const endpoint of ["/api/inspect", "/api/datasets"]) {
    const denied = await p.request.post(endpoint, {
      multipart: {
        file: {
          name: "fixture.csv",
          mimeType: "text/csv",
          buffer: Buffer.from("x\n1"),
        },
      },
      headers: { "X-Artha": "1" },
    });
    expect(denied.status()).toBe(403);
  }
});
