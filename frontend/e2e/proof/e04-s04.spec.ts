import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { type APIRequestContext, expect, test } from "@playwright/test";
import { showDownload } from "./download-response.ts";

const api = "http://127.0.0.1:8000";
const folders = "/api/folders";

async function createFolder(
	request: APIRequestContext,
	token: string,
	parentId: string,
	name: string,
) {
	const response = await request.post(`${api}${folders}`, {
		headers: { authorization: `Bearer ${token}` },
		data: { parent_id: parentId, name },
	});
	expect(response.status()).toBe(201);
	return response.json();
}

test("expand folders and page sorted contents through Swagger", async ({
	page,
	request,
}, info) => {
	test.setTimeout(90_000);
	const signup = await request.post(`${api}/api/auth/signup`, {
		data: { email: `${randomUUID()}@example.com`, password: randomUUID() },
	});
	expect(signup.status()).toBe(201);
	const signupBody = await signup.json();
	const token = signupBody.access_token as string;
	const rootResponse = await request.get(`${api}${folders}/root`, {
		headers: { authorization: `Bearer ${token}` },
	});
	expect(rootResponse.status()).toBe(200);
	const root = (await rootResponse.json()).id as string;
	const work = (await createFolder(request, token, root, "Work")).id as string;
	const reports = (await createFolder(request, token, work, "Reports"))
		.id as string;
	execFileSync(
		"../backend/.venv/bin/python",
		[
			"../backend/tests/seed_folder_listing_proof.py",
			signupBody.user.id,
			reports,
		],
		{ cwd: process.cwd(), env: process.env },
	);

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

	const execute = async (
		path: string,
		label: string,
		query: Record<string, string>,
		status: number,
		contains: string,
	) => {
		await page.goto(`${api}/docs`);
		const operation = page
			.locator(".opblock")
			.filter({ has: page.locator(`[data-path="${path}"]`) });
		await operation.locator(".opblock-summary").click();
		await operation.getByRole("button", { name: "Try it out" }).click();
		for (const [key, value] of Object.entries(query)) {
			const input = operation.locator(`tr[data-param-name="${key}"] input`);
			if (await input.count()) await input.fill(value);
			else
				await operation
					.locator(`tr[data-param-name="${key}"] select`)
					.selectOption(value);
		}
		const live = operation.locator(".live-responses-table");
		const responsePromise = page.waitForResponse(
			(response) =>
				response
					.url()
					.includes(path.replace("{folder_id}", query.folder_id ?? "")) &&
				response.request().method() === "GET",
		);
		await operation.getByRole("button", { name: "Execute" }).click();
		const response = await responsePromise;
		expect(response.status()).toBe(status);
		const body = await response.json();
		await expect(
			live.locator("tbody .response-col_status").first(),
		).toContainText(String(status));
		await expect(live).toContainText(contains);
		await live.screenshot({ path: info.outputPath(`${label}.png`) });
		await showDownload(live, response, info, label);
		const step = await page.evaluate(() => Math.floor(innerHeight * 0.75));
		const height = await page.evaluate(
			() => document.documentElement.scrollHeight,
		);
		for (
			let top = step;
			top < height && top - step + (page.viewportSize()?.height ?? 0) < height;
			top += step
		) {
			await page.evaluate((y) => window.scrollTo(0, y), top);
			await page.waitForTimeout(1500);
		}
		return body;
	};

	const children = await execute(
		`${folders}/{folder_id}/children`,
		"expand-work",
		{ folder_id: root, limit: "50" },
		200,
		"Work",
	);
	expect(children.items).toHaveLength(1);
	const first = await execute(
		`${folders}/{folder_id}/contents`,
		"alter-desc-first-page",
		{ folder_id: reports, sort: "alter", direction: "desc", limit: "1" },
		200,
		"Zulu",
	);
	expect(first.items[0].alter).toBe("Zulu");
	expect(first.next_cursor).toBeTruthy();
	const second = await execute(
		`${folders}/{folder_id}/contents`,
		"alter-desc-second-page",
		{
			folder_id: reports,
			sort: "alter",
			direction: "desc",
			limit: "1",
			cursor: first.next_cursor as string,
		},
		200,
		"Alpha",
	);
	expect(second.items[0].alter).toBe("Alpha");
	expect(second.next_cursor).toBeNull();
	const invalid = await execute(
		`${folders}/{folder_id}/contents`,
		"tampered-cursor",
		{
			folder_id: reports,
			sort: "alter",
			direction: "desc",
			limit: "1",
			cursor: `${first.next_cursor}x`,
		},
		422,
		"validation_error",
	);
	expect(invalid.error.details.fields[0].field).toBe("cursor");
});
