import { readFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";
import {
	expect,
	type Locator,
	type Response,
	type TestInfo,
} from "@playwright/test";

// Keep Swagger's original screenshot, even on phones where its controls overlap
// response text. Follow it with the actual download in a separate plain text view.
export async function showDownload(
	live: Locator,
	response: Response,
	info: TestInfo,
	label: string,
) {
	const page = live.page();
	const pending = page.waitForEvent("download");
	await live.getByText("Download", { exact: true }).click();
	const file = info.outputPath(`${label}.txt`);
	await (await pending).saveAs(file);
	const text = await readFile(file, "utf8");
	const body = await response.json();
	expect(JSON.parse(text)).toEqual(body);
	await page.goto(pathToFileURL(file).href);
	await expect(page.locator("pre")).toHaveText(text);
	// Format only the downloaded text file for the recording. Swagger is untouched.
	await page.evaluate(() => {
		const viewport = document.createElement("meta");
		viewport.name = "viewport";
		viewport.content = "width=device-width, initial-scale=1";
		document.head.append(viewport);
	});
	await page.addStyleTag({
		content:
			"pre {white-space:pre-wrap; overflow-wrap:anywhere; font:16px/1.5 monospace; padding:12px;}",
	});
	await page.screenshot({
		path: info.outputPath(`${label}-download.png`),
		fullPage: true,
	});
	// Hold the downloaded text long enough for a person watching the video.
	await page.waitForTimeout(2000);
	return body;
}
