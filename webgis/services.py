from django.db import connection


def place_ids_in_district(district_number, *, enabled_only=False):
    """Return place IDs spatially intersecting a Tehran district polygon."""
    try:
        district_number = int(district_number)
    except (TypeError, ValueError):
        return []

    enabled_clause = "AND p.is_enabled = TRUE" if enabled_only else ""
    sql = f"""
        SELECT p.id
        FROM places_place AS p
        JOIN webgis_tehrandistrict AS d
          ON d.number = %s
         AND d.is_enabled = TRUE
         AND d.geom IS NOT NULL
         AND p.geom IS NOT NULL
         AND ST_Intersects(d.geom, p.geom)
        WHERE 1=1 {enabled_clause}
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, [district_number])
        return [row[0] for row in cursor.fetchall()]


def district_statistics_rows():
    """Return counts for all district polygons using a PostGIS spatial join."""
    sql = """
        SELECT
            d.number,
            d.name,
            COUNT(p.id)::integer AS total,
            COUNT(p.id) FILTER (WHERE p.category = 'PARK')::integer AS parks,
            COUNT(p.id) FILTER (WHERE p.category = 'AMUSEMENT')::integer AS amusements,
            COUNT(p.id) FILTER (WHERE p.category = 'RECREATIONAL')::integer AS recreational,
            COUNT(p.id) FILTER (WHERE p.category = 'FOREST')::integer AS forests,
            COUNT(p.id) FILTER (WHERE p.category = 'OTHER')::integer AS others
        FROM webgis_tehrandistrict AS d
        LEFT JOIN places_place AS p
          ON p.geom IS NOT NULL
         AND d.geom IS NOT NULL
         AND ST_Intersects(d.geom, p.geom)
        WHERE d.is_enabled = TRUE
        GROUP BY d.id, d.number, d.name
        ORDER BY d.number
    """
    with connection.cursor() as cursor:
        cursor.execute(sql)
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]
