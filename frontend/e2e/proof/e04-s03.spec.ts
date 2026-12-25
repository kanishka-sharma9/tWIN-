import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

import { showDownload } from "./download-response.ts";

const api = "http://127.0.0.1:8000";
const folders = "/api/folders";

test("move, resolve a name clash and refuse a cycle in Swagger", async ({
	page,
	request,
}, info) => {
	test.setTimeout(60000);
	const signup = await request.post(`${api}/api/auth/signup`, {
		data: { email: `${randomUUID()}@example.com`, password: randomUUID() },
	});
	expect(signup.status()).toBe(201);
	const headers = {
		authorization: `Bearer ${(await signup.json()).access_token}`,
	};
	const home = await request.get(`${api}${folders}/root`, { headers });
	expect(home.status()).toBe(200);
	const root = (await home.json()).id;
	const create = async (parent: string, name: string): Promise<string> => {
		const result = await request.post(api + folders, {
			headers,
			data: { parent_id: parent, name },
		});
		expect(result.status()).toBe(201);
		return (await result.json()).id;
	};
	const work = await create(root, "Work");
	const reports = await create(work, "Reports");
	const archive = await create(root, "Archive");
	await create(archive, "reports");

	// Keep credentials out of Swagger's recorded request example.
	await page.route(
		(url) => url.origin === api && url.pathname.startsWith(folders),
		(route) =>
			route.continue({ headers: { ...route.request().headers(), ...headers } }),
	);
	const move = async (
		source: string,
		body: { parent_id: string; name?: string },
		label: string,
		error?: string,
	) => {
		await page.goto(`${api}/docs`);
		const op = page.locator(".opblock").filter({
			has: page.locator('[data-path="/api/folders/{folder_id}/move"]'),
		});
		await op.locator(".opblock-summary").click();
		await op.getByRole("button", { name: "Try it out" }).click();
		await op.locator('tr[data-param-name="folder_id"] input').fill(source);
		await op
			.locator("textarea.body-param__text")
			.fill(JSON.stringify(body, null, 2));
		const pending = page.waitForResponse(`${api}${folders}/${source}/move`);
		await op.getByRole("button", { name: "Execute" }).click();
		const result = await pending;
		expect(result.status()).toBe(error ? 409 : 200);
		const live = op.locator(".live-responses-table");
		await expect(
			live.locator("tbody .response-col_status").first(),
		).toContainText(String(result.status()));
		await expect(live).toContainText(error ?? source);
		await live.screenshot({ path: info.outputPath(`${label}.png`) });
		const response = await showDownload(live, result, info, label);
		if (error) expect(response.error.code).toBe(error);
		else expect(response).toMatchObject({ id: source, ...body });
	};

	await move(reports, { parent_id: archive }, "clash", "folder_name_taken");
	await move(reports, { parent_id: archive, name: "Annual" }, "retry");
	await move(archive, { parent_id: reports }, "cycle", "folder_cycle");
});
