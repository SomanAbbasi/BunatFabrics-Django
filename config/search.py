def search_fields(queryset, query, fields):
    matching_ids = set()
    for field in fields:
        matches = queryset.filter(**{f"{field}__icontains": query}).values("pk")
        matching_ids.update(match["pk"] for match in matches)
    return matching_ids
