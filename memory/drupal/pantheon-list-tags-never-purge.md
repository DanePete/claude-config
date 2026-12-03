---
name: pantheon-list-tags-never-purge
description: pantheon_advanced_page_cache with no saved settings renames every *_list tag to *_emit_list, which nothing purges; listings and list-built JSON sit at the edge for the full max-age after content changes
metadata:
  type: reference
---

# A Pantheon page built from a list never purges on a list change

**Symptom:** an editor changes content (ticks a Featured flag, adds a product, edits a price)
and the listing, a search page or a JSON file built from "all products" keeps the old state for
hours. Drupal's own caches are fine; the response is an edge HIT with a large `age`. It reads
as a broken invalidation in your code, and isn't.

**Cause:** `pantheon_advanced_page_cache` decides from `override_list_tags`
(`CacheableResponseSubscriber::getOverrideListTagsSetting()`). When
`pantheon_advanced_page_cache.settings` **was never saved, the value is NULL and the module
treats it as TRUE**, its legacy 1.0 behaviour: every `*_list` tag in the Surrogate-Key header is
renamed `*_emit_list`. Drupal invalidates `node_list`, `commerce_product_list`,
`search_api_list:<index>`, which never match the renamed keys, so those responses only leave
the edge on max-age (12 hours on a typical Pantheon site). Tags for a single entity
(`commerce_product:12`) still purge, so a page that already *shows* the changed item does update.
That's why it slips past testing: untick something visible and it works; tick something that
isn't on the page yet and it doesn't.

**Confirm:** `curl -sI <url> -H "Pantheon-Debug: 1"`; look for `_emit_list` in
`surrogate-key-raw`, plus `x-cache: HIT` and a large `age`. `drush cget
pantheon_advanced_page_cache.settings` reports that the config does not exist. A local ddev
check never shows it, since there's no edge.

**Fix, choosing between two:**

- Save `override_list_tags: false` (the module's own current recommendation). It's one config
  change, but every save of any node or product then purges every page carrying that list tag,
  which on most sites means most pages.
- **A targeted tag (what sisal did, 2026-11-30):** put a custom tag with no `_list` in its
  name on just the responses built from the list. Fire it from a service tagged
  `cache_tags_invalidator` when any of their real `*_list` inputs is invalidated. Pantheon's own
  invalidator then purges it like any entity tag. Use `Cache::invalidateTags()` inside the
  invalidator: injecting `cache_tags.invalidator` into it is circular. See
  `sisal_search/src/Cache/CatalogueEdgeInvalidator.php`.

Also note that Drupal's internal `page_cache` ignores a response's `max-age: 0`. A "don't
cache this stale copy" response still lands there until a tag clears it, so the rebuild that
replaces a stale copy should fire the same tag.

Related: [[edge-ttl-vs-tag-purge]], [[caching]].
