/** Study Walk-Forward keeps its own page, including links to its trials and attempts. */
export const studyWalkForward = (query: URLSearchParams) =>
  query.get("view") === "studies" || query.has("attempt") || query.has("trial");
