## How to work
- Use the Go version and module layout in `go.mod`.
- Pass `context.Context` first, wrap errors with `%w`, and never ignore one silently.
- Know how every goroutine stops. Define small interfaces where they are used.

## Check
`gofmt`, `go vet`, `go test`, and the race detector for concurrent code.

## Example
Ask: "Saving an order can hang forever. Bound it."
```go
ctx, cancel := context.WithTimeout(ctx, 2*time.Second)
defer cancel()
if err := store.Save(ctx, order); err != nil {
	return fmt.Errorf("save order %s: %w", order.ID, err)
}
```
