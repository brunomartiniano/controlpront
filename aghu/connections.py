from django.db import connections

class AGHUDatabaseConnection:
    def execute(self, raw_query, *params):
        with connections['aghu'].cursor() as cursor:
            cursor.execute(raw_query, params)
            columns = [col[0] for col in cursor.description]
            rows = cursor.fetchall()
            # Retorna lista de dicts
            return [dict(zip(columns, row)) for row in rows]
