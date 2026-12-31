{# Fails when the filled share drops, which is how a change in the post template would show up. #}
{% test mostly_not_null(model, column_name, at_least) %}
select count({{ column_name }})::numeric / nullif(count(*), 0) as filled_share
from {{ model }}
having count({{ column_name }}) < {{ at_least }} * count(*)
{% endtest %}
