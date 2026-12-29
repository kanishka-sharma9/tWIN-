import {
	useInfiniteQuery,
	useQuery,
	useQueryClient,
} from "@tanstack/react-query";
import {
	ArrowDown,
	ArrowUp,
	ChevronRight,
	FileText,
	Folder,
	FolderInput,
	FolderPlus,
	FolderTree,
	House,
	LayoutGrid,
	List,
	Pencil,
	RefreshCw,
	TextSearch,
} from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";
import { api, unwrap } from "@/api/client";
import { useUser } from "@/auth/context";
import { Button } from "@/components/ui/Button";
import { type Action, Editor } from "@/explorer/Editor";
import { labels, type Place, type Sort, Tree } from "@/explorer/Folders";
import "@/explorer/explorer.css";

const columns = Object.keys(labels) as Sort[];
const date = new Intl.DateTimeFormat(undefined, {
	dateStyle: "medium",
	timeStyle: "short",
});
export function Home() {
	const user = useUser();
	const client = useQueryClient();
	const [params, setParams] = useSearchParams();
	const [action, setAction] = useState<Action>();
	const [creating, setCreating] = useState(false);
	const [notice, setNotice] = useState("");
	const [tree, setTree] = useState(false);
	const [grid, setGrid] = useState(false);
	const [sort, setSort] = useState<Sort>("name");
	const [direction, setDirection] = useState<"asc" | "desc">("asc");
	const root = useQuery({
		queryKey: ["vault", user.id, "root"],
		queryFn: () => unwrap(api.GET("/api/folders/root")),
	});
	const id = params.get("folder") ?? root.data?.id ?? "";
	const listing = useInfiniteQuery({
		queryKey: ["vault", user.id, "contents", id, sort, direction],
		enabled: !!id && !!root.data,
		initialPageParam: undefined as string | undefined,
		queryFn: ({ pageParam }) =>
			unwrap(
				api.GET("/api/folders/{folder_id}/contents", {
					params: {
						path: { folder_id: id },
						query: { sort, direction, cursor: pageParam },
					},
				}),
			),
		getNextPageParam: (p) => p.next_cursor,
	});
	const path = listing.data?.pages[0]?.breadcrumbs ?? [];
	const current = path.at(-1);
	const items = listing.data?.pages.flatMap((p) => p.items) ?? [];
	async function create() {
		if (!current || creating) return;
		setCreating(true);
		try {
			const child = await unwrap(
				api.POST("/api/folders", { body: { parent_id: current.id } }),
			);
			setAction({ kind: "New folder", item: child });
			setNotice(`Created ${child.name}`);
			void client.invalidateQueries({ queryKey: ["vault", user.id] });
		} catch {
			setNotice("Couldn’t create a folder. Refresh and try again.");
		} finally {
			setCreating(false);
		}
	}
	function go(place: Place) {
		setParams(place.id === root.data?.id ? {} : { folder: place.id });
		setTree(false);
		setNotice("");
	}
	function refresh() {
		void client.resetQueries({ queryKey: ["vault", user.id] });
	}
	function order(column: Sort) {
		setDirection(column === sort && direction === "asc" ? "desc" : "asc");
		setSort(column);
	}
	return (
		<section className="explorer">
			<aside className={tree ? "shown" : ""}>
				<h2>
					<FolderTree />
					Folders
				</h2>
				{root.data && <Tree root={root.data} path={path} choose={go} />}
			</aside>
			<div className="workspace">
				<div className="trail">
					<button
						type="button"
						className="mobile"
						aria-label="Toggle folders"
						aria-expanded={tree}
						onClick={() => setTree(!tree)}
					>
						<FolderTree />
					</button>
					<nav aria-label="Breadcrumb">
						{path.map((place, index) => (
							<button type="button" key={place.id} onClick={() => go(place)}>
								{index === 0 ? <House /> : <ChevronRight />}
								<span>{place.name}</span>
							</button>
						))}
					</nav>
					<button
						type="button"
						aria-label="Refresh"
						onClick={() => {
							setNotice("");
							refresh();
						}}
					>
						<RefreshCw />
					</button>
				</div>
				<div className="heading">
					<h1>{current?.name ?? "Vault"}</h1>
					<div className="flex gap-2">
						<Button
							variant="outline"
							onClick={() => setAction({ kind: "Check pair" })}
							disabled={!current}
						>
							<TextSearch />
							Check pair
						</Button>
						<Button
							disabled={!current || creating}
							onClick={() => void create()}
						>
							<FolderPlus />
							New folder
						</Button>
					</div>
				</div>
				<div className="tools">
					<span role="status">
						{notice ||
							(current
								? items.length +
									(listing.hasNextPage ? "+" : "") +
									(items.length === 1 ? " item" : " items")
								: "")}
					</span>
					<select
						aria-label="Sort by"
						value={sort}
						onChange={(e) => {
							setSort(e.target.value as Sort);
							setDirection("asc");
						}}
					>
						{columns.map((key) => (
							<option key={key} value={key}>
								{labels[key]}
							</option>
						))}
					</select>
					<button
						type="button"
						aria-label="Reverse sort"
						onClick={() => order(sort)}
					>
						{direction === "asc" ? <ArrowUp /> : <ArrowDown />}
					</button>
					<button
						type="button"
						aria-label="List view"
						aria-pressed={!grid}
						onClick={() => setGrid(false)}
					>
						<List />
					</button>
					<button
						type="button"
						aria-label="Grid view"
						aria-pressed={grid}
						onClick={() => setGrid(true)}
					>
						<LayoutGrid />
					</button>
				</div>
				{root.isError || listing.isError ? (
					<div role="alert">
						Couldn’t load this folder.{" "}
						<Button variant="outline" onClick={refresh}>
							Retry
						</Button>{" "}
						<Button onClick={() => setParams({})}>Go home</Button>
					</div>
				) : !current ? (
					<p>Loading your vault…</p>
				) : items.length === 0 ? (
					<div className="empty">
						<FolderPlus size={60} />
						<h2>This folder is empty</h2>
						<p>Create a folder to start organizing {current.name}.</p>
						<Button
							variant="outline"
							onClick={() => void create()}
							disabled={creating}
						>
							Create a folder
						</Button>
					</div>
				) : (
					<>
						<div className={grid ? "tiles" : "details"}>
							{!grid && (
								<div className="columns">
									{columns.map((key) => (
										<button key={key} type="button" onClick={() => order(key)}>
											{labels[key]}
											{key === sort &&
												(direction === "asc" ? <ArrowUp /> : <ArrowDown />)}
										</button>
									))}
								</div>
							)}
							{items.map((item) => (
								<div className="entry" key={item.kind + item.id}>
									{item.kind === "folder" ? (
										<button
											type="button"
											className="identity"
											onClick={() => go(item)}
										>
											<Folder fill="currentColor" />
											<span>{item.name}</span>
										</button>
									) : (
										<div className="identity">
											<FileText />
											<span>{item.name}</span>
										</div>
									)}
									<span className="alter">{item.alter ?? "—"}</span>
									<span>{item.type ?? "—"}</span>
									<span>
										{item.size_bytes === null
											? "—"
											: `${item.size_bytes.toLocaleString()} B`}
									</span>
									<time dateTime={item.modified_at}>
										{date.format(new Date(item.modified_at))}
									</time>
									{item.kind === "folder" && (
										<div className="actions">
											<button
												type="button"
												title="Rename"
												aria-label={`Rename ${item.name}`}
												onClick={() => setAction({ kind: "Rename", item })}
											>
												<Pencil />
											</button>
											<button
												type="button"
												title="Move"
												aria-label={`Move ${item.name}`}
												onClick={() => setAction({ kind: "Move", item })}
											>
												<FolderInput />
											</button>
										</div>
									)}
								</div>
							))}
						</div>
						{listing.hasNextPage && (
							<Button
								disabled={listing.isFetching}
								variant="outline"
								onClick={() => void listing.fetchNextPage()}
							>
								Load more
							</Button>
						)}
					</>
				)}
			</div>
			{action && root.data && current && (
				<Editor
					action={action}
					root={root.data}
					current={current}
					close={() => setAction(undefined)}
					saved={(message) => {
						setAction(undefined);
						setNotice(message);
						refresh();
					}}
				/>
			)}
		</section>
	);
}
