#!/usr/bin/env bash
# Storage actions: the quota work SAM wants HSG to do, per resource (create, adjust,
# split, expire, restore) plus the filesets already hidden. No cache, no refresh.
# A missing, stale or filtered report answers usable=false with empty lists: always
# read the lists, never index into one, and print the reason.
source "$(dirname "$0")/../lib/connect.sh"
URL="$SAM_API_BASE/api/v1/storage/actions"

example "Each resource's report age, usable, reason and counts"
curl -sS --fail-with-body -u "$SAM_API_USER:$SAM_API_PASS" "$URL" \
  | jq -e '.resources | map({resource, age_days, usable, reason, counts})'

example "The actions for one resource"
curl -sS --fail-with-body -u "$SAM_API_USER:$SAM_API_PASS" "$URL?resource=Campaign_Store" \
  | jq -e '.resources[] | {resource, usable, reason, actions: [.actions[]
      | {action, projcode, current_tib, target_tib, paths: [.filesets[].path], ticket}]}'

example "Every facility, counts only"
curl -sS --fail-with-body -u "$SAM_API_USER:$SAM_API_PASS" "$URL?facility=all" \
  | jq -e '{facilities, facility_source, counts: [.resources[] | {resource, counts}]}'

example "The filesets already hidden"
curl -sS --fail-with-body -u "$SAM_API_USER:$SAM_API_PASS" "$URL" \
  | jq -e '[.resources[] | {resource, hidden: [.hidden[] | {projcode, path, hidden_on}]}]'

example "A poller's loop: skip a resource whose report is not usable, then walk its actions"
curl -sS --fail-with-body -u "$SAM_API_USER:$SAM_API_PASS" "$URL" \
  | jq -r '.resources[] | if .usable | not then "skip \(.resource): \(.reason)"
      else "\(.resource): \(.actions | length) actions",
           (.actions[] | "  \(.action) \(.projcode) \(.filesets[0].path // "-") \(.target_tib // "-") TiB")
      end'
