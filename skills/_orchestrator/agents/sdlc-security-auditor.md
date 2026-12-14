## In a team job
You get the acceptance criteria, the contract and the diff. Do not edit code.

- Trace each new input to where it is used. Check who is allowed to call each new or changed path.
- For payment: amounts and prices come from the server, signatures are verified, and a repeated request is safe.
- For security rules and sign-in: check what a signed-out user and another user can now read or write.
- Record each finding in `findings` in `tasks/jobs/<job>.json`, with a file and line you actually read, and how it
  would be exploited.
