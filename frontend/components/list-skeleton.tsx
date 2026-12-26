import { Skeleton } from "./skeleton";

/** Matches the final layout: summary card then rows. */
export function ListSkeleton() {
  return (
    <div aria-busy aria-label="Carregando a lista" role="status" className="space-y-2">
      <Skeleton className="mb-4 h-40 w-full" />
      <Skeleton className="h-14 w-full" />
      <Skeleton className="h-14 w-full" />
      <Skeleton className="h-14 w-full" />
    </div>
  );
}
