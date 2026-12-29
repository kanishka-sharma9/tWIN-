import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

test("organize a vault and verify the moved files after reload", async ({
	page,
}, info) => {
	test.setTimeout(90000);
	const proof = Boolean(process.env.EXPLORER_DEMO);
	const pause = async () => {
		if (proof) await page.waitForTimeout(1150);
	};
	const button = (name: string) =>
		page.getByRole("button", { name, exact: true });
	const open = (name: string) =>
		page.locator(".entry").getByRole("button", { name, exact: true }).click();
	const create = async (name: string) => {
		await button("New folder").click();
		await page.getByLabel("Folder name").fill(name);
		await pause();
		await button("Save").click();
		await expect(
			page.locator(".entry").getByRole("button", { name, exact: true }),
		).toBeVisible();
	};
	const shot = async (name: string) => {
		await expect
			.poll(() =>
				page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
			)
			.toBe(true);
		await pause();
		await page.screenshot({
			scale: "css",
			path: info.outputPath(`${name}.png`),
		});
	};
	await page.goto("/signup");
	await page
		.getByLabel("Email")
		.fill(`studio-${randomUUID().slice(0, 6)}@example.com`);
	await page.getByLabel("Password", { exact: true }).fill(randomUUID());
	const signup = page.waitForResponse((r) =>
		r.url().endsWith("/api/auth/signup"),
	);
	await pause();
	await button("Sign up").click();
	const user = (await (await signup).json()).user;
	await expect(page.getByText("This folder is empty")).toBeVisible();
	await create("Studio");
	await create("Archive");
	const created = page.waitForResponse(
		(r) => r.url().endsWith("/api/folders") && r.request().method() === "POST",
	);
	await create("Reports");
	const reports = (await (await created).json()).id;
	if (proof) {
		const folder = reports;
		if (!folder) throw Error("Missing folder ID");
		execFileSync(
			"uv",
			["run", "python", "tests/seed_folder_listing_proof.py", user.id, folder],
			{ cwd: "../backend" },
		);
	}
	await button("Grid view").click();
	await shot("folders");
	if (proof) {
		await open("Reports");
		await expect(page.locator(".entry")).toHaveCount(2);
		await shot("before");
		await page
			.getByRole("navigation", { name: "Breadcrumb" })
			.getByRole("button", { name: "Home" })
			.click();
	}
	await button("Rename Reports").click();
	await page.getByLabel("Folder name").fill("Archive");
	await button("Rename").click();
	await expect(page.getByRole("alert")).toContainText("already exists");
	await shot("conflict");
	await page.getByLabel("Folder name").fill("Annual reports");
	await pause();
	await button("Rename").click();
	await button("Move Annual reports").click();
	await page
		.getByRole("dialog")
		.getByRole("button", { name: "Studio" })
		.click();
	await shot("move");
	await button("Move").click();
	await expect(page.locator(".entry")).toHaveCount(2);
	await open("Studio");
	await open("Annual reports");
	await expect(
		page.getByRole("heading", { name: "Annual reports" }),
	).toBeVisible();
	await page.reload();
	await expect(
		page.getByRole("navigation", { name: "Breadcrumb" }),
	).toContainText("Studio");
	await expect(
		page.getByRole("heading", { name: "Annual reports" }),
	).toBeVisible();
	if (proof) {
		await expect(page.locator(".entry")).toHaveCount(2);
		await page.getByLabel("Sort by").selectOption("alter");
		await pause();
		await button("Reverse sort").click();
		await expect(page.locator(".alter").first()).toHaveText("Zulu");
		await shot("files");
		await button("Check pair").click();
		await page.getByLabel("File name").fill("Report.pdf");
		await page.getByLabel("Alter", { exact: true }).fill("Alpha");
		await button("Add another pair").click();
		await page.getByLabel("File name 2").fill("Report.pdf");
		await page.getByLabel("Alter 2").fill("Bravo");
		await pause();
		await page
			.getByRole("dialog")
			.getByRole("button", { name: "Check pair" })
			.click();
		await expect(page.getByRole("dialog")).toContainText(
			"Home/Studio/Annual reports",
		);
		await expect(page.getByText("Available in this vault.")).toBeVisible();
		await page.getByRole("dialog").evaluate((dialog) => (dialog.scrollTop = 0));
		await shot("pair");
		await button("Cancel").click();
	}
	await page
		.getByRole("navigation", { name: "Breadcrumb" })
		.getByRole("button", { name: "Studio" })
		.click();
	await expect(button("Move Annual reports")).toBeVisible();
	await shot("persisted");
});
