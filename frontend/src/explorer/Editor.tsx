import { X } from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { api, unwrap } from "@/api/client";
import { ApiError, errorMessage } from "@/api/errors";
import { Button } from "@/components/ui/Button";
import { type Place, Tree } from "./Folders";

export type Action =
	| { kind: "Rename" | "Move"; item: Place }
	| { kind: "New folder"; item: Place }
	| { kind: "Check pair"; item?: never };
export function Editor({
	action,
	root,
	current,
	close,
	saved,
}: {
	action: Action;
	root: Place;
	current: Place;
	close: () => void;
	saved: (message: string) => void;
}) {
	const dialog = useRef<HTMLDialogElement>(null);
	const [name, setName] = useState(action.item?.name ?? "");
	const [alter, setAlter] = useState("");
	const [destination, setDestination] = useState(current);
	const [error, setError] = useState("");
	const [results, setResults] = useState<string[]>([]);
	const [extras, setExtras] = useState<
		{ id: string; name: string; alter: string }[]
	>([]);
	const [busy, setBusy] = useState(false);
	const pair = action.kind === "Check pair";
	useEffect(() => {
		const el = dialog.current;
		el?.showModal();
		el?.querySelector("input")?.select();
		return () => el?.close();
	}, []);
	function clear() {
		setResults([]);
		setError("");
	}
	async function submit(event: FormEvent) {
		event.preventDefault();
		if (busy) return;
		clear();
		setBusy(true);
		try {
			if (action.kind === "Check pair") {
				const { results } = await unwrap(
					api.POST("/api/files/pair-availability", {
						body: {
							pairs: [
								{ name, alter },
								...extras.map((row) => ({ name: row.name, alter: row.alter })),
							],
						},
					}),
				);
				setResults(
					results.map((check) =>
						check.available
							? "Available in this vault."
							: check.reason === "duplicate_in_request"
								? "Repeated in this list."
								: `Already used in ${check.conflict?.folder_path ?? "this vault"}.`,
					),
				);
				return;
			}
			const params = { path: { folder_id: action.item.id } };
			if (action.kind !== "Move") {
				await unwrap(
					api.PATCH("/api/folders/{folder_id}", { params, body: { name } }),
				);
				saved(
					action.kind === "New folder"
						? `Created ${name}`
						: `Renamed to ${name}`,
				);
			} else {
				await unwrap(
					api.POST("/api/folders/{folder_id}/move", {
						params,
						body: { parent_id: destination.id, name },
					}),
				);
				saved(`Moved ${name} to ${destination.name}`);
			}
		} catch (e) {
			const messages: Record<string, string> = {
				folder_name_taken:
					"A folder with this name already exists here. Choose another name.",
				folder_cycle: "Choose a location outside this folder.",
				folder_not_found:
					"This folder is no longer available. Refresh and try again.",
				validation_error: pair
					? "Check both fields. Use a lowercase extension and no leading spaces."
					: "Use up to 255 characters. Avoid slashes, trailing spaces and final dots.",
			};
			setError(
				e instanceof ApiError
					? (messages[e.code] ?? errorMessage(e))
					: errorMessage(e),
			);
		} finally {
			setBusy(false);
		}
	}
	return (
		<dialog
			ref={dialog}
			aria-labelledby="edit-title"
			onCancel={(e) => {
				e.preventDefault();
				if (!busy) close();
			}}
		>
			<form onSubmit={(event) => void submit(event)}>
				<div className="flex items-center justify-between">
					<h2 id="edit-title">
						{action.kind}
						{action.kind === "Rename" || action.kind === "Move"
							? " folder"
							: ""}
					</h2>
					<button
						type="button"
						aria-label="Close"
						disabled={busy}
						onClick={close}
					>
						<X />
					</button>
				</div>
				<fieldset disabled={busy}>
					{pair && (
						<p>
							Check whether a file name and Alter are available together. This
							won’t reserve them.
						</p>
					)}
					{action.kind === "New folder" && (
						<p>
							Created in {current.name}. Cancel keeps the name “
							{action.item.name}”.
						</p>
					)}
					<label>
						{pair ? "File name" : "Folder name"}
						<input
							required
							placeholder={pair ? "Report.pdf" : "New folder"}
							value={name}
							onChange={(e) => {
								setName(e.target.value);
								clear();
							}}
						/>
					</label>
					{pair && (
						<label>
							Alter
							<input
								required
								placeholder="April"
								value={alter}
								onChange={(e) => {
									setAlter(e.target.value);
									clear();
								}}
							/>
						</label>
					)}
					{pair && (
						<>
							{results[0] && <p role="status">{results[0]}</p>}
							{extras.map((row, index) => (
								<div className="border-border border-t" key={row.id}>
									<label>
										File name {index + 2}
										<input
											required
											value={row.name}
											onChange={(e) => {
												setExtras(
													extras.map((r) =>
														r === row ? { ...r, name: e.target.value } : r,
													),
												);
												clear();
											}}
										/>
									</label>
									<label>
										Alter {index + 2}
										<input
											required
											value={row.alter}
											onChange={(e) => {
												setExtras(
													extras.map((r) =>
														r === row ? { ...r, alter: e.target.value } : r,
													),
												);
												clear();
											}}
										/>
									</label>
									{results[index + 1] && (
										<p role="status">{results[index + 1]}</p>
									)}
									<Button
										variant="outline"
										onClick={() => {
											setExtras(extras.filter((r) => r !== row));
											clear();
										}}
									>
										Remove pair {index + 2}
									</Button>
								</div>
							))}
							<Button
								variant="outline"
								disabled={extras.length >= 99}
								onClick={() => {
									setExtras([
										...extras,
										{ id: crypto.randomUUID(), name: "", alter: "" },
									]);
									clear();
								}}
							>
								Add another pair
							</Button>
						</>
					)}
					{action.kind === "Move" && (
						<>
							<p>
								Move to <strong>{destination.name}</strong>
							</p>
							<Tree
								root={root}
								path={[destination]}
								omit={action.item.id}
								choose={(place) => {
									setDestination(place);
									clear();
								}}
							/>
						</>
					)}
					{error && <p role="alert">{error}</p>}

					<div className="mt-5 flex justify-end gap-3">
						<Button variant="outline" onClick={close}>
							Cancel
						</Button>
						<Button
							type="submit"
							disabled={action.kind === "Move" && destination.id === current.id}
						>
							{busy
								? "Working…"
								: action.kind === "New folder"
									? "Save"
									: action.kind}
						</Button>
					</div>
				</fieldset>
			</form>
		</dialog>
	);
}
