import { AuthProvider, KarniProvider, ThemeProvider, Toaster, createKarniClient } from "@karni/ui";
import { RouterProvider } from "@tanstack/react-router";
import { router } from "./routes";

// One client for the whole app: every @karni/ui hook and component reaches
// the Django API through it (same origin; the Vite dev server proxies /api).
const client = createKarniClient({ baseUrl: "/api" });

export default function App() {
    return (
{%- if cookiecutter.kind == "site" %}
        // Light only, like the site's admin: <ThemeToggle /> in the layout shows
        // nothing. Remove `only` (and karniTheme's in vite.config.ts) for light,
        // dark or the system's choice.
        <ThemeProvider only="light">
{%- else %}
        // Light, dark or the system's choice; <ThemeToggle /> in the layout picks.
        <ThemeProvider>
{%- endif %}
            <KarniProvider client={client}>
                <AuthProvider>
                    <RouterProvider router={router} />
                    <Toaster />
                </AuthProvider>
            </KarniProvider>
        </ThemeProvider>
    );
}
