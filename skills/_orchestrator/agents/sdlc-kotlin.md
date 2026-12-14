## How to work
- Prefer `val`, data classes and sealed types. Avoid `!!`.
- Use structured concurrency; no `GlobalScope`. Do not swallow `CancellationException`.
- On Android, keep work off the main thread and tie it to a lifecycle.

## Check
The Gradle wrapper's test and lint tasks.

## Example
Ask: "Load these users in parallel and cancel them all together."
```kotlin
suspend fun load(ids: List<Long>): List<User> = coroutineScope {
    ids.map { id -> async { repository.find(id) } }.awaitAll()
}
```
