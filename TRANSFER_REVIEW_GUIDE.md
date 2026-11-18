# Reviewing transfers

Open a row in **Transfers** to compare both bank entries. **From date** is the sending bank's date; **To date** is the receiving bank's date. Missing bank entries show **Not available**.

## Keep the panel beside the table

Choose **Pin panel**. Navigation collapses to icons and the table remains available beside the review panel. Click another row to update the panel. Approval keeps a pinned panel open. **Unpin panel** restores the regular review popup and your previous navigation width. Close restores the page layout.

| Shortcut | Action |
|---|---|
| Tab / Shift + Tab | Move between controls |
| Enter / Space | Activate a focused row or button |
| Ctrl + Alt + P | Pin / unpin the open panel |
| Ctrl + Alt + E | Expand / compact the open panel |
| Ctrl + Alt + Up / Down | Previous / next transfer |
| Escape | Close the current menu or panel |

## Compare alternatives

When eligible alternatives exist, the panel shows the engine's selected pair and up to three additional candidates, with bank, date, amount, description and evidence score. The selector retains all candidates returned by the matching run. If fewer than three alternatives pass the checks, fewer are shown.

Alternative display does not relax matching rules or approve anything. A bank entry reserved by an identified or approved pair cannot be reused. A comparison-only alternative remains unavailable for approval. New alternative details appear after running matching again; old saved results are not rewritten.

## Notes and mentions

Type **@**, choose an active team member using the arrow keys and **Enter**, then write your note. Press **Enter** again or choose **Send note**. Use **Shift + Enter** for a new line. The note is saved with its author, time and record context. Each selected user receives a private notification in the notification bell and inbox. Notes can be sent without approving a transfer. These mentions do not send email.

The shared notes control is also used for company, bank, customer, team, exception and notification-rule details. Create and save a new record before sending mentions against it. Sending a description note does not erase the description being edited; use the form's Save button to update the record itself.

## Results removed by a reset

An open browser can still display a result after its database records are reset. It cannot be approved. The panel checks that its matching run exists; a save against a subsequently removed run closes the stale panel and reloads current transfers. Import statements and run matching again to create fresh results. Deleted results are never silently reassigned to another run.
