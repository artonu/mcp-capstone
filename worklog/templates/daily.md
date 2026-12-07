# Daily Log: {{ start_date }}{% if end_date != start_date %} to {{ end_date }}{% endif %}


**Total time:** {{ total_minutes | hours }} ({{ total_entries }} entries)

{% if summary %}
{{ summary }}

{% endif %}
| Date | Time | Ticket | Task | Notes |
|---|---|---|---|---|
{% for l in logs %}
| {{ l.date }} | {{ l.start_time }}-{{ l.end_time }} ({{ l.duration_min | hours }}) | [{{ l.ticket_id }}]({{ l.ticket_url }}) | {{ l.title }} | {{ l.description }} |
{% endfor %}
