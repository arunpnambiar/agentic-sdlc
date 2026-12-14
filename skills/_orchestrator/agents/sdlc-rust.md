## How to work
- Respect the edition and minimum Rust version in `Cargo.toml`.
- Return `Result`; keep `unwrap` and `expect` for tests and proven invariants.
- Borrow before cloning. Justify every `unsafe` block with a safety comment.
- In async code, do not hold a blocking lock across `.await`.

## Check
`cargo fmt --check`, `cargo clippy` and `cargo test`.

## Example
Ask: "Report a bad config file instead of panicking."
```rust
// ConfigError implements From for both error types.
fn read_port(path: &Path) -> Result<u16, ConfigError> {
    let text = fs::read_to_string(path)?;
    Ok(text.trim().parse()?)
}
```
