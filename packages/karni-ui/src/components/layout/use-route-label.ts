/**
 * The staff app's menu text for a route, from the API's schema.
 *
 *   const label = useRouteLabel();
 *   routeNavItems(paths, { pathname, label });
 *
 * `/faqs` reads "Questions (FAQ)" when the model says
 * `verbose_name_plural = "questions (FAQ)"`. Until the schema has loaded, and
 * for a route that is not a resource, the label is the path's
 * ({@link routeLabel}). Escape hatch: pass your own `label` to routeNavItems,
 * or wrap this one (`(path) => mine[path] ?? label(path)`).
 */
import * as React from "react";
import { useParsedSchemaIfKnown } from "../../schema/useSchema";
import { resourceRouteLabel, routeLabel } from "./route-nav";

/** Experimental. The menu text for a route: its resource's label, else {@link routeLabel}. */
export function useRouteLabel(
  fallback: (path: string) => string = routeLabel,
): (path: string) => string {
  const schema = useParsedSchemaIfKnown();
  return React.useMemo(() => resourceRouteLabel(schema?.resources, fallback), [schema, fallback]);
}
