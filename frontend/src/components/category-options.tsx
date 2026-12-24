import type { Category } from "@/lib/api";
import { KIND_NAMES, KINDS, pathOf } from "@/lib/categories";

/** The categories in use as options of a list, by kind. Some can be left out. */
export function CategoriesByKind({
  all,
  without = [],
}: {
  all: Category[];
  without?: Category[];
}) {
  return KINDS.map((kind) => (
    <CategoryOptions
      key={kind}
      label={KIND_NAMES[kind]}
      some={all.filter(
        (one) => one.kind === kind && one.is_active && !without.includes(one),
      )}
      all={all}
    />
  ));
}

export function CategoryOptions({
  label,
  some,
  all,
}: {
  label: string;
  some: Category[];
  all: Category[];
}) {
  if (some.length === 0) return null;
  return (
    <optgroup label={label}>
      {some.map((one) => (
        <option key={one.id} value={one.id}>
          {pathOf(all, one)}
        </option>
      ))}
    </optgroup>
  );
}
