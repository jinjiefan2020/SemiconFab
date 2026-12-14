// Shared by the catalog, comparison page and capital estimator, including offline use.
function hasPriceRange(item) {
  return !!item &&
    ["reported", "category_estimate", "observed_listing"].includes(item.basis) &&
    Number.isFinite(item.low_usd) && Number.isFinite(item.high_usd) &&
    item.low_usd >= 0 && item.high_usd >= item.low_usd;
}

function missingPrice(lang) {
  return lang.startsWith("zh") ? "暂无价格" : "Price unavailable";
}

function priceContext(item, lang) {
  const year = String(item.as_of || "").match(/^[0-9]{4}/)?.[0];
  const zh = lang.startsWith("zh");
  const source = item.basis === "reported" ? (zh ? "公开报道" : "Public report")
    : item.basis === "category_estimate" ? (zh ? "类别工程估算" : "Category estimate")
    : (zh ? "公开挂牌" : "Listing");
  return [year, source].filter(Boolean).join(" · ");
}
