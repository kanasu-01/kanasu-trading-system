// Keep sub-paise simulated slippage visible without binary floating-point tails.
const format = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 10 });
export const formatFillPrice = (price: number) => format.format(price);
