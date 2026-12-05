// The items page, rendered with its API mocked. The `-` in the file name keeps
// TanStack Router from reading this file as a route.
import { createRoot, type Root } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import i18n from "i18next";
import "@/i18n";
import type { Item } from "@/lib/schemas/items";
import { Route } from "@/routes/_authenticated/index";

vi.mock("@/lib/api/items", () => ({
  listItems: (): Promise<Item[]> =>
    Promise.resolve([
      {
        id: "1",
        name: "Notebook",
        description: null,
        owner_id: "owner",
        created_at: "2026-03-14T15:05:00Z",
        updated_at: "2026-11-02T09:30:00+00:00",
      },
    ]),
  createItem: vi.fn(),
}));

// Dates render in the reader's time zone; pin one so the expected text holds
// on every machine.
process.env.TZ = "UTC";

let root: Root;

afterEach(() => root.unmount());

/** The text of the one item row's cells, once the list has loaded. */
async function renderRow(language: string): Promise<string[]> {
  await i18n.changeLanguage(language);
  const ItemsPage = Route.options.component;
  if (!ItemsPage) throw new Error("the items route has no component");
  // The router splits the page into its own chunk; load it before rendering.
  await ItemsPage.preload?.();
  const container = document.createElement("div");
  root = createRoot(container);
  root.render(
    <QueryClientProvider client={new QueryClient()}>
      <ItemsPage />
    </QueryClientProvider>,
  );
  return vi.waitFor(() => {
    const cells = container.querySelectorAll("tbody tr td");
    expect(cells).toHaveLength(4);
    return [...cells].map((cell) => cell.textContent);
  });
}

// Spacing differs between ICU versions (a narrow no-break space before "PM"),
// so each case matches the parts every version agrees on.
test.each([
  ["en", [/Mar 14, 2026.*3:05/, /Nov 2, 2026.*9:30/]],
  ["pt", [/14 de mar\.? de 2026.*15:05/, /2 de nov\.? de 2026.*09:30/]],
  ["es", [/14 mar 2026.*15:05/, /2 nov 2026.*9:30/]],
])(
  "shows when an item was created and last changed, in %s",
  async (language, [created, updated]) => {
    const [, , createdText, updatedText] = await renderRow(language);
    expect(createdText).toMatch(created);
    expect(updatedText).toMatch(updated);
  },
);
