import { test, expect } from "@playwright/test";

test("critical flow: upload -> review -> validate -> export", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Upload Center" })).toBeVisible();

  // The test dataset file must exist before running this E2E.
  await page.setInputFiles('input[name="file"]', "../data/dataset/files/demo-lowconf.png");
  await page.getByRole("button", { name: "Upload Invoice" }).click();

  await page.waitForTimeout(3000);
  await expect(page.getByRole("heading", { name: "Inbox" })).toBeVisible();

  await page.getByRole("button", { name: "Review" }).first().click();

  await expect(page.getByRole("button", { name: "Revalidate" })).toBeVisible();
  await page.getByRole("checkbox", { name: "Force READY on revalidate" }).check();
  await page.getByLabel("Override reason (used only if force-ready checked)").fill("e2e override");
  await page.getByRole("button", { name: "Revalidate" }).click();

  await page.getByRole("button", { name: "Export" }).click();
  await expect(page.getByText(/Exported v/)).toBeVisible();
});
