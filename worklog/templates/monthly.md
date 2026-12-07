# Monthly Work Report: {{ start_date }} to {{ end_date }}

**Total time:** {{ total_minutes | hours }} across {{ total_entries }} entries on {{ days_worked }} day{{ 's' if days_worked != 1 else '' }}

{% if summary %}
## Highlights

{{ summary }}

{% endif %}
## Time by day

| Date | Entries | Time |
|---|---|---|
{% for d in by_date %}
| {{ d.key }} | {{ d.entries }} | {{ d.minutes | hours }} |
{% endfor %}

## Time by ticket

| Ticket | Entries | Time |
|---|---|---|
{% for t in by_ticket %}
| {{ t.key }} | {{ t.entries }} | {{ t.minutes | hours }} |
{% endfor %}
