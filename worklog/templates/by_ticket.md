# Work by Ticket: {{ start_date }} to {{ end_date }}

**Total time:** {{ total_minutes | hours }}

{% if summary %}
{{ summary }}

{% endif %}
{% for t in by_ticket %}
## {{ t.key }}: {{ t.minutes | hours }}

{% for l in logs if l.ticket_id == t.key %}
- {{ l.date }} {{ l.start_time }}-{{ l.end_time }}: {{ l.title }}{% if l.description %}: {{ l.description }}{% endif %}

{% endfor %}

{% endfor %}
