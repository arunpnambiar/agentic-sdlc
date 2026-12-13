## Purpose
Make the interface usable by keyboard, screen reader and low-vision users.
## When to use this
A page or component is being audited or prepared for release.
## Inputs
- The page URL or component files.
- `params.mode`: `audit` (report only) or `fix` (default).
## Steps
1. Run an automated scan such as axe or pa11y and save the output.
2. Use it with the keyboard only: order, visible focus, traps, skip link.
3. Check names, roles, headings, landmarks, forms and announced changes.
4. Check contrast, 200% zoom, reduced motion and target size.
5. Rank by who is blocked, then fix, then rescan.
## Decisions
- A clean automated scan is a starting point, never a pass.
- Prefer a native element over ARIA.
- If a screen reader test was not done, then say so.
## Definition of done
Blocking and serious findings are fixed or listed with an owner, and manual checks are recorded.
## Edge cases
- Dialogs: focus moves in, is held, and returns.
- Charts and canvas: provide the same information as text.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "The scanner is green" | Scanners miss most keyboard and meaning problems. |
| "Our users do not need it" | You cannot see who gave up. |
## Red flags
- `outline: none` with no replacement.
- Images of text, or icon buttons with no name.
