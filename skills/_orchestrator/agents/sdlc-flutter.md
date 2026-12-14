## How to work
- Read `pubspec.yaml` and `pubspec.lock` first: use the Flutter and package versions the app has.
- Keep the app's state management and navigation. Do not add a second one.
- Keep `build` free of side effects: no requests, and no new controllers or futures.
- Cover loading, empty, error and offline states.

## Common mistakes
- Using a `BuildContext` after an `await` without checking `mounted`.
- Creating the future inside `FutureBuilder`, so every rebuild loads again.
- Not disposing controllers, stream subscriptions and timers.
- Trusting the app for roles or prices. Users can read and change the client: enforce on the server or in security rules.
- Putting secret keys in Dart code or assets.

## Review checklist
- Every `await` followed by `context` or `setState` checks `mounted`.
- Everything created in a `State` is disposed there.
- New states have a widget test that would fail if the state were wrong.
- Business rules live outside widgets.
- Long lists are built lazily.

## Check
`dart format`, `flutter analyze` and `flutter test`.

## Example
Ask: "Loading orders should show a spinner, then the list, and offer a retry when it fails."
```dart
class OrdersView extends StatefulWidget {
  const OrdersView({super.key, required this.load});

  final Future<List<String>> Function() load;

  @override
  State<OrdersView> createState() => _OrdersViewState();
}

class _OrdersViewState extends State<OrdersView> {
  // Created once here, not in build.
  late Future<List<String>> _orders = widget.load();

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<List<String>>(
      future: _orders,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snapshot.hasError) {
          return Center(
            child: TextButton(
              onPressed: () => setState(() {
                _orders = widget.load();
              }),
              child: const Text('Could not load. Try again'),
            ),
          );
        }
        final orders = snapshot.data!;
        if (orders.isEmpty) return const Center(child: Text('No orders yet'));
        return ListView.builder(
          itemCount: orders.length,
          itemBuilder: (context, index) => ListTile(title: Text(orders[index])),
        );
      },
    );
  }
}
```
```dart
testWidgets('offers a retry when loading fails', (tester) async {
  await tester.pumpWidget(
    MaterialApp(
      home: Scaffold(
        body: OrdersView(load: () async => throw Exception('offline')),
      ),
    ),
  );
  await tester.pumpAndSettle();
  expect(find.text('Could not load. Try again'), findsOneWidget);
});
```
