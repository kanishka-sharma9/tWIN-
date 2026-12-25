import { randomUUID } from "node:crypto";
import { expect, type Locator, test } from "@playwright/test";

import { showDownload } from "./download-response.ts";

const api = "http://127.0.0.1:8000";
const folders = "/api/folders";

test("create and rename folders through Swagger UI", async ({
	page,
	request,
}, info) => {
	test.setTimeout(60000);
	const signup = await request.post(`${api}/api/auth/signup`, {
		data: { email: `${randomUUID()}@example.com`, password: randomUUID() },
	});
	expect(signup.status()).toBe(201);
	const token = (await signup.json()).access_token;
	// Attach authorization after Swagger renders its example so recordings exclude credentials.
	await page.route(
		(url) => url.origin === api && url.pathname.startsWith(folders),
		(route) =>
			route.continue({
				headers: {
					...route.request().headers(),
					authorization: `Bearer ${token}`,
				},
			}),
	);
	const open = async (path: string) => {
		await page.goto(`${api}/docs`);
		const op = page
			.locator(".opblock")
			.filter({ has: page.locator(`[data-path="${path}"]`) });
		await op.locator(".opblock-summary").click();
		await op.getByRole("button", { name: "Try it out" }).click();
		return op;
	};
	const execute = async (
		op: Locator,
		path: string,
		status: number,
		label: string,
		expected: string,
		body?: Record<string, string>,
	) => {
		if (body)
			await op
				.locator("textarea.body-param__text")
				.fill(JSON.stringify(body, null, 2));
		const response = page.waitForResponse(api + path);
		await op.getByRole("button", { name: "Execute" }).click();
		const result = await response;
		expect(result.status()).toBe(status);
		const live = op.locator(".live-responses-table");
		await expect(
			live.locator("tbody .response-col_status").first(),
		).toContainText(String(status));
		await expect(live).toContainText(expected);
		await live.screenshot({ path: info.outputPath(`${label}.png`) });
		return showDownload(live, result, info, label);
	};

	const root = `${folders}/root`;
	const home = await execute(await open(root), root, 200, "home", "Home");
	const post = await open(folders);
	const created = await execute(post, folders, 201, "default", "New folder", {
		parent_id: home.id,
	});
	expect(created.parent_id).toBe(home.id);
	const patch = await open(`${folders}/{folder_id}`);
	await patch.locator('tr[data-param-name="folder_id"] input').fill(created.id);
	const renamed = await execute(
		patch,
		`${folders}/${created.id}`,
		200,
		"rename",
		"NEW FOLDER",
		{ name: "NEW FOLDER" },
	);
	expect(renamed.id).toBe(created.id);
	const clash = await execute(
		await open(folders),
		folders,
		409,
		"conflict",
		"folder_name_taken",
		{ parent_id: home.id, name: "new folder" },
	);
	expect(clash.error.code).toBe("folder_name_taken");
});
