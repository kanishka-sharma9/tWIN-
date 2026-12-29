import { useInfiniteQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, Folder, House } from "lucide-react";
import { useState } from "react";
import { api, unwrap } from "@/api/client";
import { useUser } from "@/auth/context";

export type Place = { id: string; name: string };
export type Sort = "name" | "alter" | "type" | "size" | "modified";
export const labels = {
	name: "Name",
	alter: "Alter",
	type: "Type",
	size: "Size",
	modified: "Modified",
} as const;

export function Tree({
	root,
	path,
	choose,
	omit,
}: {
	root: Place;
	path: Place[];
	choose: (place: Place) => void;
	omit?: string;
}) {
	return (
		<div className="tree">
			<button
				type="button"
				aria-current={path.at(-1)?.id === root.id ? "location" : undefined}
				onClick={() => choose(root)}
			>
				<House />
				{root.name}
			</button>
			<Children parent={root.id} path={path} choose={choose} omit={omit} />
		</div>
	);
}
function Children({
	parent,
	path,
	choose,
	omit,
}: {
	parent: string;
	path: Place[];
	choose: (place: Place) => void;
	omit?: string;
}) {
	const user = useUser();
	const [open, setOpen] = useState<Record<string, boolean>>({});
	const query = useInfiniteQuery({
		queryKey: ["vault", user.id, "children", parent],
		initialPageParam: undefined as string | undefined,
		queryFn: ({ pageParam }) =>
			unwrap(
				api.GET("/api/folders/{folder_id}/children", {
					params: { path: { folder_id: parent }, query: { cursor: pageParam } },
				}),
			),
		getNextPageParam: (p) => p.next_cursor,
	});
	return (
		<>
			{query.isPending && <p>Loading folders…</p>}
			{query.data?.pages
				.flatMap((page) => page.items)
				.filter((child) => child.id !== omit)
				.map((child) => {
					const expanded =
						open[child.id] ?? path.some((p) => p.id === child.id);
					return (
						<div key={child.id}>
							<div className="branch">
								{child.has_children ? (
									<button
										type="button"
										aria-label={
											(expanded ? "Collapse " : "Expand ") + child.name
										}
										aria-expanded={expanded}
										onClick={() => setOpen({ ...open, [child.id]: !expanded })}
									>
										{expanded ? <ChevronDown /> : <ChevronRight />}
									</button>
								) : (
									<span />
								)}
								<button
									type="button"
									aria-current={
										path.at(-1)?.id === child.id ? "location" : undefined
									}
									onClick={() => choose(child)}
								>
									<Folder />
									<span className="truncate">{child.name}</span>
								</button>
							</div>
							{child.has_children && expanded && (
								<div className="nested">
									<Children
										parent={child.id}
										path={path}
										choose={choose}
										omit={omit}
									/>
								</div>
							)}
						</div>
					);
				})}
			{query.isError ? (
				<button type="button" onClick={() => void query.refetch()}>
					Retry folders
				</button>
			) : (
				query.hasNextPage && (
					<button
						type="button"
						disabled={query.isFetching}
						onClick={() => void query.fetchNextPage()}
					>
						More folders
					</button>
				)
			)}
		</>
	);
}
