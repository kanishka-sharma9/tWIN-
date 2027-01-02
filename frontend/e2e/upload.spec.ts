import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

test("upload, recover and reopen", async ({ page }, info) => {
	test.setTimeout(90000);
	const proof = process.env.TWIN_MAX_FILE_BYTES === "8";
	const shot = async (name: string) => {
		await expect
			.poll(() =>
				page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
			)
			.toBe(true);
		if (proof) await page.waitForTimeout(1500);
		await page.screenshot({
			scale: "css",
			path: info.outputPath(`${name}.png`),
		});
	};
	const button = (name: string) =>
		page.getByRole("button", { name, exact: true });
	await page.goto("/signup");
	await page
		.getByLabel("Email")
		.fill(`studio-${randomUUID().slice(0, 8)}@example.com`);
	await page.getByLabel("Password", { exact: true }).fill(randomUUID());
	await button("Sign up").click();
	await expect(page.getByText(/Use different Alters/)).toBeVisible();
	await shot("start");
	await button("New folder").click();
	await page.getByLabel("Folder name").fill("Notes");
	await button("Save").click();
	const folder = page
		.locator(".entry")
		.getByRole("button", { name: "Notes", exact: true });
	await expect(folder).toBeVisible();
	if (info.project.use.hasTouch) {
		const box = await folder.boundingBox();
		if (!box) throw Error("Folder missing");
		await folder.dispatchEvent("pointerdown", {
			pointerType: "touch",
			clientX: box.x + 5,
			clientY: box.y + 5,
		});
		await expect(button("Upload here")).toBeVisible();
		await folder.dispatchEvent("pointerup", { pointerType: "touch" });
	} else await folder.click({ button: "right" });
	await button("Upload here").click();
	const pick = async (data: string) =>
		page.getByLabel("Choose file").setInputFiles({
			name: "notes.txt",
			mimeType: "text/plain",
			buffer: Buffer.from(data),
		});
	const alter = page.getByLabel("Alter", { exact: true });
	const name = page.getByLabel("Name", { exact: true });
	await pick(proof ? "123456789" : "blue");
	await expect(name).toHaveValue("notes.txt");
	await expect(alter).toHaveValue("");
	await expect(button("Upload file")).toBeDisabled();
	await alter.fill("Blue");
	await expect(page.getByText("Available in this vault.")).toBeVisible();
	if (proof) {
		await button("Upload file").click();
		await expect(page.getByRole("alert")).toContainText("File too large");
		await shot("oversize");
		await pick("blue");
		await expect(alter).toHaveValue("Blue");
	}
	await name.fill("draft.txt");
	await expect(page.getByText("Available in this vault.")).toBeVisible();
	await shot("available");
	await button("Upload file").click();
	await expect(page.locator(".entry")).toContainText("draft.txt");
	await expect(page.locator(".storage")).toContainText("4 B used");
	await shot("saved");
	await button("Upload").click();
	await pick("gold");
	await name.fill("draft.txt");
	await alter.fill("Blue");
	await expect(page.getByText(/Already used in Home\/Notes/)).toBeVisible();
	await expect(button("Upload file")).toBeDisabled();
	await shot("taken");
	await alter.fill("Gold");
	await expect(page.getByText("Available in this vault.")).toBeVisible();
	await button("Upload file").click();
	await expect(page.locator(".entry")).toHaveCount(2);
	await page
		.getByRole("navigation", { name: "Breadcrumb" })
		.getByRole("button", { name: "Home" })
		.click();
	await folder.click();
	await page.reload();
	await expect(page.locator(".entry")).toHaveCount(2);
	for (const value of ["Blue", "Gold"]) {
		const row = page.locator(".entry").filter({ hasText: value });
		await expect(row).toContainText("draft.txt");
		await expect(row.locator(".file-size")).toHaveText("4 B");
	}
	await expect(page.locator(".storage")).toContainText("8 B used");
	if (process.env.TWIN_VAULT_QUOTA_BYTES === "8")
		await expect(page.getByText("Storage full")).toBeVisible();
	await shot("reopened");
});
