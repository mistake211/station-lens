Eve online Market Scanning tool.

Uncheck **Use budget** to browse without spending limits. This bypasses **Max per item** and **Recommended only** while keeping the other filters active. Allocation amounts show a dash. With **Max days** at zero, returns assume trades large enough for percentage fees to apply. A time limit uses the largest batch within that limit and includes minimum fees. Turning the budget back on restores your previous amounts.

Open **Risk filters…** above the calculation settings to edit thresholds and choose which warnings exclude rows. Clear **Show flagged items** to apply those exclusions. A single selected warning hides a row. Unselected warnings remain visible in **Risk flags**. Changes apply to the current snapshot without a rescan and do not reallocate the budget.

## Market Overview

Select a hub and click **Refresh order book** to browse all items with public orders at the station, including one-sided markets. The table shows best prices, units at those prices, order counts and gross spreads before fees. Search by name or type ID, sort by a heading, or select a market filter. Refreshing this view skips history requests and keeps the previous trading plan.

**Station Trading** also fills this overview before collecting regional history. Choose 500, 1,000, 2,500 or **All spreads** for deeper coverage. All spreads requests history for every item with a positive spread. With no cache, allow about 11 minutes per 1,000 items at the app's 95-request-per-minute pace. The order book is a snapshot from the start of the scan. Check fresh prices after a long scan. Cancelling retains the previous completed plan and any overview already loaded.

Both detailed scanners default to 500. On upgrade, a saved 250-item trading scan or 60/250-contract scan moves to 500 once. Subsequent selections are remembered.

## Contract Arbitrage

Switch tabs to scan the newest 25–2,500 public item exchanges at a hub station or choose **All eligible** to check every qualifying listing. Select Demo for fictional listings. Contract scans and station trading run independently. The contract tab remembers its own station, scan size, sales tax and profit filter.

The scanner combines repeated stacks and estimates selling the entire bundle into station buy orders, taking the highest available prices first and respecting minimum quantities. It skips requests for items, recognized blueprint records and bundles without sufficient bids. Net profit equals gross bids after sales tax minus the contract price. ROI divides that profit by the contract price. Each contract is priced independently, so two rows may rely on the same orders.

Select a row to review its contents and copy the contract ID. Verify the listing and current bids in EVE. Cached prices, item condition and changes since the scan can affect actual proceeds. Station Lens does not accept contracts or place orders.
