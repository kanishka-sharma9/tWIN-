import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

const api = "http://127.0.0.1:8000";
const path = "/api/files/pair-availability";

test("check pairs through Swagger UI", async ({ page, request }, info) => {
	// Until uploads land, a proof run can supply a short-lived test token for
	// a vault containing Report.pdf / April in Home. Otherwise use an empty vault.
	let token = process.env.TWIN_PROOF_PAIR_TOKEN;
	const seeded = Boolean(token);
	if (!token) {
		const signup = await request.post(`${api}/api/auth/signup`, {
			data: { email: `${randomUUID()}@example.com`, password: randomUUID() },
		});
		expect(signup.status()).toBe(201);
		token = (await signup.json()).access_token;
	}
	// Set the real Authorization header only on this request, after Swagger
	// renders its curl example, so no token is captured in the video.
	await page.route(api + path, async (route) => {
		await route.continue({
			headers: {
				...route.request().headers(),
				authorization: `Bearer ${token}`,
			},
		});
	});
	await page.goto(`${api}/docs`);
	const op = page.locator(".opblock-post").filter({
		has: page.locator(`[data-path="${path}"]`),
	});
	await op.locator(".opblock-summary").click();
	await op.getByRole("button", { name: "Try it out" }).click();
	const live = op.locator(".live-responses-table");
	const execute = async (
		pairs: { name: string; alter: string }[],
		status: number,
	) => {
		await op
			.locator("textarea.body-param__text")
			.fill(JSON.stringify({ pairs }, null, 2));
		const response = page.waitForResponse(api + path);
		await op.getByRole("button", { name: "Execute" }).click();
		const result = await response;
		expect(result.status()).toBe(status);
		await expect(
			live.locator("tbody .response-col_status").first(),
		).toContainText(String(status));
		await live.scrollIntoViewIfNeeded();
		return result.json();
	};

	const free = { available: true, reason: null, conflict: null };
	const variants = await execute(
		[
			{ name: "notes.txt", alter: "draft" },
			{ name: "notes.txt", alter: "Draft" },
			{ name: "Notes.txt", alter: "draft" },
			{ name: "Notes.txt", alter: "Draft" },
		],
		200,
	);
	expect(variants.results).toEqual([free, free, free, free]);
	await expect(live).toContainText("available");
	await live.screenshot({ path: info.outputPath("case-variants.png") });

	const body = await execute(
		[
			{ name: "Report.pdf", alter: "April  " },
			{ name: "report.pdf", alter: "April" },
			{ name: "Budget", alter: "Q2" },
			{ name: "Budget", alter: "Q2" },
		],
		200,
	);
	const duplicate = {
		available: false,
		reason: "duplicate_in_request",
		conflict: null,
	};
	const taken = {
		available: false,
		reason: "pair_taken",
		conflict: {
			file_id: expect.any(String),
			name: "Report.pdf",
			alter: "April",
			folder_path: "Home",
		},
	};
	expect(body.results).toEqual([
		seeded ? taken : free,
		free,
		duplicate,
		duplicate,
	]);
	await expect(live).toContainText("duplicate_in_request");
	if (seeded) await expect(live).toContainText("pair_taken");
	await live.screenshot({ path: info.outputPath("availability.png") });
	// On narrow screens Swagger puts the last rows below a scroll boundary.
	const scrolled = await live
		.locator("pre")
		.first()
		.evaluate((element) => {
			element.scrollTop = element.scrollHeight;
			return element.scrollTop > 0;
		});
	if (scrolled) {
		await live.screenshot({ path: info.outputPath("duplicates.png") });
	}

	const uppercase = await execute(
		[{ name: "Report.PDF", alter: "April" }],
		422,
	);
	expect(uppercase.error.code).toBe("validation_error");
	await expect(live).toContainText("uppercase_extension");
	await live.screenshot({ path: info.outputPath("uppercase.png") });

	const invalid = await execute([{ name: "Report.pdf", alter: "" }], 422);
	expect(invalid.error.code).toBe("validation_error");
	await expect(live).toContainText("pairs.0.alter");
	await live.screenshot({ path: info.outputPath("invalid.png") });

	await page.unroute(api + path);
	const unauthorized = await execute(
		[{ name: "Report.pdf", alter: "April" }],
		401,
	);
	expect(unauthorized.error.code).toBe("unauthorized");
	await expect(live).toContainText("unauthorized");
	await live.screenshot({ path: info.outputPath("unauthorized.png") });
});
