-- Analytical SQL queries for College Event Statistics Portal.
-- These queries work against the normalized database populated by both:
-- 1. University-provided OJAS 2K26 Excel import
-- 2. New portal entries added by coordinators

-- 1. Hosting school / department-wise event count.
SELECT d.code, d.name, COUNT(e.id) AS event_count
FROM departments d
JOIN events e ON e.department_id = d.id
GROUP BY d.code, d.name
ORDER BY event_count DESC, d.code;

-- 2. Participation count by event category.
SELECT c.name AS category, COUNT(ep.id) AS participation_count
FROM event_participants ep
JOIN events e ON e.id = ep.event_id
JOIN event_categories c ON c.id = e.category_id
GROUP BY c.name
ORDER BY participation_count DESC, c.name;

-- 3. Participant school-wise participation volume.
SELECT COALESCE(pd.code, 'External') AS participant_school,
       COALESCE(pd.name, 'External / Unknown') AS participant_school_name,
       COUNT(ep.id) AS participation_count
FROM event_participants ep
JOIN participants p ON p.id = ep.participant_id
LEFT JOIN departments pd ON pd.id = p.department_id
GROUP BY COALESCE(pd.code, 'External'), COALESCE(pd.name, 'External / Unknown')
ORDER BY participation_count DESC;

-- 4. Internal vs external participation.
SELECT p.participant_type, COUNT(ep.id) AS participation_count
FROM event_participants ep
JOIN participants p ON p.id = ep.participant_id
GROUP BY p.participant_type
ORDER BY participation_count DESC;

-- 5. Data source mix: imported Excel vs manual portal entries vs sample seed data.
SELECT COALESCE(ep.source_system, e.source_system, 'manual') AS data_source,
       COUNT(ep.id) AS participation_count
FROM event_participants ep
JOIN events e ON e.id = ep.event_id
GROUP BY COALESCE(ep.source_system, e.source_system, 'manual')
ORDER BY participation_count DESC;

-- 6. Month-wise event trend.
SELECT TO_CHAR(e.event_date, 'YYYY-MM') AS event_month,
       COUNT(e.id) AS event_count
FROM events e
GROUP BY TO_CHAR(e.event_date, 'YYYY-MM')
ORDER BY event_month;

-- 7. OJAS 2K26 event-wise registration count.
SELECT e.name AS event_name,
       d.code AS hosting_school,
       COUNT(ep.id) AS registrations
FROM events e
JOIN departments d ON d.id = e.department_id
LEFT JOIN event_participants ep ON ep.event_id = e.id
WHERE e.source_system = 'OJAS_2K26_UNIVERSITY_EXCEL'
GROUP BY e.name, d.code
ORDER BY registrations DESC, e.name;

-- 8. Data quality checks from raw Excel import.
SELECT validation_status,
       COUNT(*) AS row_count
FROM raw_import_records
GROUP BY validation_status
ORDER BY row_count DESC;

-- 9. Raw Excel rows where university identifier was not a valid email or recognizable roll number.
SELECT source_row_number,
       participant_name,
       university_identifier,
       event_name,
       participant_department_name,
       validation_message
FROM raw_import_records
WHERE validation_message IS NOT NULL
ORDER BY source_row_number;

-- 10. Composite Department Engagement Score.
WITH dept_base AS (
  SELECT d.id AS department_id,
         d.code,
         d.name,
         COUNT(DISTINCT e.id) AS event_count,
         COUNT(ep.id) AS participation_count,
         COUNT(DISTINCT ep.participant_id) AS unique_participants,
         COUNT(cr.id) AS awards_count
  FROM departments d
  LEFT JOIN events e ON e.department_id = d.id
  LEFT JOIN event_participants ep ON ep.event_id = e.id
  LEFT JOIN competition_results cr ON cr.event_id = e.id
  GROUP BY d.id, d.code, d.name
), max_values AS (
  SELECT GREATEST(MAX(event_count), 1) AS max_events,
         GREATEST(MAX(unique_participants), 1) AS max_unique,
         GREATEST(MAX(awards_count), 1) AS max_awards
  FROM dept_base
)
SELECT b.code,
       b.name,
       b.event_count,
       b.unique_participants,
       b.awards_count,
       ROUND(
         40.0 * b.event_count / m.max_events +
         40.0 * b.unique_participants / m.max_unique +
         20.0 * b.awards_count / m.max_awards,
         2
       ) AS engagement_score
FROM dept_base b
CROSS JOIN max_values m
ORDER BY engagement_score DESC, b.code;
