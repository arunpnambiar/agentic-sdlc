## How to work
- Check the version first. Use standalone components, signals and built-in control flow only where it supports them.
- In AngularJS projects, follow its patterns; do not mix in modern Angular without an agreed migration.
- Keep logic in services, use typed forms, and end subscriptions when the component is destroyed.

## Check
The project's lint, test and production build commands.

## Example
Ask: "Show a list of users with an empty state."
```ts
@Component({
  selector: "app-user-list",
  template: `@for (user of users(); track user.id) { <p>{{ user.name }}</p> } @empty { <p>No users</p> }`,
})
export class UserListComponent {
  readonly users = input.required<User[]>();
}
```
