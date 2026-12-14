## How to work
- Use semantic elements first; add ARIA only where no element does the job.
- Every control has a label, is reachable by keyboard and shows focus.
- Reuse the project's design tokens, breakpoints and naming. Lay out with flex and grid.

## Check
The project's lint and build, then keyboard use and a narrow screen. Say what you could not look at.

## Example
Ask: "Build an email sign-up form."
```html
<form method="post" action="/subscribe">
  <label for="email">Email</label>
  <input id="email" name="email" type="email" autocomplete="email" required>
  <button type="submit">Subscribe</button>
</form>
```
