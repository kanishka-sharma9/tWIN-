import { useQuery } from "@tanstack/react-query";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { api, unwrap } from "@/api/client";
import { ApiError, errorMessage } from "@/api/errors";
import type { components } from "@/api/schema";
import { Button } from "@/components/ui/Button";
import type { Place } from "./Folders";

type Usage = components["schemas"]["Usage"];
function bytes(value: number) {
	for (const [size, unit] of [
		[1_000_000_000, "GB"],
		[1_000_000, "MB"],
		[1000, "KB"],
	] as const) {
		if (value >= size && value % size === 0) return `${value / size} ${unit}`;
	}
	return `${value.toLocaleString()} B`;
}

export function Storage({ owner }: { owner: string }) {
	const query = useQuery({
		queryKey: ["vault", owner, "usage"],
		queryFn: () => unwrap(api.GET("/api/vault/usage")),
		retry: false,
	});
	if (query.isError)
		return (
			<div className="storage">
				Couldn’t check storage.{" "}
				<button type="button" onClick={() => void query.refetch()}>
					Retry storage
				</button>
			</div>
		);
	if (!query.data) return <p className="storage">Checking storage…</p>;
	return <Capacity usage={query.data} />;
}

function Capacity({ usage }: { usage: Usage }) {
	return (
		<div className="storage">
			<meter
				aria-label="Storage used"
				value={Math.min(usage.used_bytes, usage.quota_bytes)}
				max={usage.quota_bytes}
			/>
			<span>
				{bytes(usage.used_bytes)} used of {bytes(usage.quota_bytes)}
			</span>
			<strong>
				{usage.remaining_bytes === 0
					? "Storage full"
					: `${bytes(usage.remaining_bytes)} remaining`}
			</strong>
			<span>{bytes(usage.max_file_bytes)} per file</span>
		</div>
	);
}

function extension(name: string) {
	const index = name.lastIndexOf(".");
	return index > 0 ? name.slice(index) : "";
}

export function Upload({
	destination,
	close,
	saved,
	refreshUsage,
}: {
	destination: Place;
	close: () => void;
	saved: (message: string) => void;
	refreshUsage: () => void;
}) {
	const dialog = useRef<HTMLDialogElement>(null);
	const [file, setFile] = useState<File>();
	const [name, setName] = useState("");
	const [alter, setAlter] = useState("");
	const [error, setError] = useState("");
	const [busy, setBusy] = useState(false);
	const [check, setCheck] = useState({
		name: "",
		alter: "",
		message: "",
		available: false,
	});
	const [retry, setRetry] = useState(0);
	useEffect(() => {
		const el = dialog.current;
		el?.showModal();
		return () => el?.close();
	}, []);
	useEffect(() => {
		if (!name.trim() || !alter.trim()) return;
		let stale = false;
		const timer = setTimeout(
			() => {
				void unwrap(
					api.POST("/api/files/pair-availability", {
						body: { pairs: [{ name, alter }] },
					}),
				)
					.then(({ results }) => {
						const pair = results[0];
						if (!pair) throw new Error("Missing availability result");
						if (!stale)
							setCheck({
								name,
								alter,
								available: pair.available,
								message: pair.available
									? "Available in this vault."
									: `Already used in ${pair.conflict?.folder_path ?? "this vault"}. Change Name or Alter.`,
							});
					})
					.catch((e: unknown) => {
						if (!stale)
							setCheck({
								name,
								alter,
								available: false,
								message:
									e instanceof ApiError && e.code === "validation_error"
										? "Check both fields. Use a lowercase extension and no leading spaces."
										: errorMessage(e),
							});
					});
			},
			retry === 0 ? 300 : 250,
		);
		return () => {
			stale = true;
			clearTimeout(timer);
		};
	}, [name, alter, retry]);
	function clear() {
		setError("");
		setCheck({ name: "", alter: "", available: false, message: "" });
	}
	const checked =
		!!name.trim() &&
		!!alter.trim() &&
		check.name === name &&
		check.alter === alter;
	const ready = file && checked && check.available && !busy;
	async function submit(event: FormEvent) {
		event.preventDefault();
		if (!file || !ready) return;
		setBusy(true);
		setError("");
		try {
			const result = await unwrap(
				api.POST("/api/files", {
					body: { file: file.name, name, alter, folder_id: destination.id },
					bodySerializer: ({ name, alter, folder_id }) => {
						const data = new FormData();
						data.set("name", name);
						data.set("alter", alter);
						data.set("folder_id", folder_id);
						data.set("file", file);
						return data;
					},
				}),
			);
			saved(`Uploaded ${result.name} to ${destination.name}`);
		} catch (e) {
			if (e instanceof ApiError) {
				if (e.code === "pair_taken") {
					const path = e.details.folder_path;
					setCheck({
						name,
						alter,
						available: false,
						message: `Already used in ${typeof path === "string" ? path : "this vault"}. Change Name or Alter.`,
					});
					return;
				}
				if (e.code === "quota_exceeded" || e.code === "file_too_large") {
					refreshUsage();
					setError(
						e.code === "quota_exceeded"
							? "Not enough storage. Choose a smaller file."
							: `File too large. Choose a file up to ${bytes(Number(e.details.max_file_bytes))}.`,
					);
					return;
				}
				if (e.code === "folder_not_found") {
					setError(
						"Folder unavailable. Cancel and choose another destination.",
					);
					return;
				}
			}
			setError(errorMessage(e));
		} finally {
			setBusy(false);
		}
	}
	return (
		<dialog
			ref={dialog}
			aria-labelledby="upload-title"
			onCancel={(event) => {
				event.preventDefault();
				if (!busy) close();
			}}
		>
			<form onSubmit={(event) => void submit(event)}>
				<h2 id="upload-title">Upload to {destination.name}</h2>
				<fieldset disabled={busy}>
					<label>
						Choose file
						<input
							type="file"
							required
							onChange={(event) => {
								const selected = event.target.files?.[0];
								setFile(selected);
								setName(selected?.name ?? "");
								clear();
								setRetry((value) => value + 1);
							}}
						/>
					</label>
					<label>
						Name
						<input
							required
							value={name}
							onChange={(event) => {
								setName(event.target.value);
								clear();
							}}
						/>
					</label>
					{file && extension(name) !== extension(file.name) && (
						<p>Changing the extension may change which app opens this file.</p>
					)}
					<label>
						Alter
						<input
							required
							placeholder="e.g. Draft"
							value={alter}
							onChange={(event) => {
								setAlter(event.target.value);
								clear();
							}}
						/>
					</label>
					<p>Use an Alter to tell files with the same name apart.</p>
					{name.trim() && alter.trim() && (
						<p role="status">{checked ? check.message : "Checking pair…"}</p>
					)}
					{checked && !check.available && (
						<Button
							variant="outline"
							onClick={() => {
								clear();
								setRetry((value) => value + 1);
							}}
						>
							Check again
						</Button>
					)}
					{error && <p role="alert">{error}</p>}
					<div className="mt-5 flex justify-end gap-3">
						<Button variant="outline" onClick={close}>
							Cancel
						</Button>
						<Button type="submit" disabled={!ready}>
							{busy ? "Uploading…" : "Upload file"}
						</Button>
					</div>
				</fieldset>
			</form>
		</dialog>
	);
}
