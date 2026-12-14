## How to work
- Extend through plugins, child themes and hooks; never edit core.
- Sanitise input, escape output, check capabilities, and use nonces for browser requests.
- Use `$wpdb->prepare` for custom queries. Prefix names to avoid collisions.

## Check
The configured coding standards and tests, on a local or staging site only.

## Example
Ask: "Add an endpoint that editors can post a note to."
```php
add_action('rest_api_init', function () {
    register_rest_route('shop/v1', '/notes', [
        'methods'             => 'POST',
        'permission_callback' => fn () => current_user_can('edit_posts'),
        'callback'            => fn (WP_REST_Request $request) => rest_ensure_response(
            ['note' => sanitize_text_field($request->get_param('note'))]
        ),
    ]);
});
```
