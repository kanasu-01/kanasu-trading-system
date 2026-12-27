import type { Listing } from "@/components/MarketSearch";

export function rankListings(items: Listing[], query: string): Listing[] {
  const term = query.trim().toLowerCase();
  function score(item: Listing) {
    const fields = [item.symbol, item.name, item.id, ...(item.aliases ?? [])].map(
      (value) => value.toLowerCase(),
    );
    if (fields.includes(term)) return 0;
    if (fields.some((value) => value.startsWith(term))) return 1;
    if (fields.some((value) => value.includes(term))) return 2;
    return 3;
  }
  return items
    .map((item) => ({ item, rank: score(item) }))
    .filter(({ rank }) => rank < 3)
    .sort(
      (a, b) =>
        a.rank - b.rank ||
        a.item.symbol.localeCompare(b.item.symbol) ||
        Date.parse(b.item.start) - Date.parse(a.item.start) ||
        b.item.exchange.localeCompare(a.item.exchange) ||
        a.item.id.localeCompare(b.item.id),
    )
    .map(({ item }) => item);
}
