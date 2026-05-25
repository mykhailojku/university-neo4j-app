"""Database access layer - no Streamlit dependencies."""

import json
from datetime import datetime

from neo4j import GraphDatabase


def path_to_readable(path) -> str:
    """Convert a Neo4j Path object to a human-readable markdown string."""
    nodes = list(path.nodes)
    rels  = list(path.relationships)

    def node_str(n) -> str:
        label = next(iter(n.labels), "Node")
        props = dict(n.items())
        name  = (
            props.get("name")
            or props.get("topic")
            or props.get("id")
            or props.get("date")
            or n.element_id[:12]
        )
        return f"**[{label}]** {name}"

    parts = [node_str(nodes[0])]
    for i, rel in enumerate(rels):
        if rel.start_node.element_id == nodes[i].element_id:
            arrow = f" ->`{rel.type}`-> "
        else:
            arrow = f" <-`{rel.type}`<- "
        parts.append(arrow + node_str(nodes[i + 1]))
    return "".join(parts)


class Database:
    def __init__(self, uri: str, user: str, password: str) -> None:
        self._driver = GraphDatabase.driver(uri, auth=(user, password))
        self._driver.verify_connectivity()

    def close(self) -> None:
        self._driver.close()

    def _query(self, cypher: str, params: dict | None = None) -> list[dict]:
        """
        Execute a Cypher query that returns data (e.g., MATCH, RETURN).

        Args:
            cypher: The Cypher query string.
            params: Optional dictionary of parameters for the query.

        Returns:
            A list of dictionaries, one per result row, mapping column names to values.
        """
        with self._driver.session() as s:
            return [r.data() for r in s.run(cypher, params or {})]

    def _write(self, cypher: str, params: dict | None = None) -> None:
        """
        Execute a Cypher query that modifies the database (e.g., CREATE, MERGE, DELETE, SET).

        Args:
            cypher: The Cypher query string.
            params: Optional dictionary of parameters for the query.
        """
        with self._driver.session() as s:
            s.run(cypher, params or {}).consume()

    def _path_records(self, cypher: str, params: dict | None = None) -> list:
        """
        Execute a Cypher query and return raw Record objects (not converted to dicts).

        Args:
            cypher: The Cypher query string, typically returning Path values.
            params: Optional dictionary of parameters for the query.

        Returns:
            A list of neo4j.Record objects, allowing direct access to Path or other complex types.
        """
        with self._driver.session() as s:
            return list(s.run(cypher, params or {}))

    def get_lectures(self) -> list[dict]:
        """
        Retrieve all lectures in the database.

        Returns:
            A list of dictionaries, each with 'id' and 'topic' for a lecture.
        """
        return self._query(
            "MATCH (l:Lecture) RETURN l.id AS id, l.topic AS topic ORDER BY l.topic"
        )

    def get_lecture_participants(self, lecture_id: str) -> list[dict]:
        """
        Get all students participating in a given lecture.

        Args:
            lecture_id: The ID of the lecture.

        Returns:
            A list of dictionaries, each with 'name' and 'matr' (matriculation number) for a student.
        """
        return self._query(
            """
            MATCH (s:Student)-[:HEARS]->(l:Lecture {id: $lid})
            RETURN s.name AS name, s.matriculationNumber AS matr
            ORDER BY s.name ASC
            """,
            {"lid": lecture_id},
        )

    def add_participant(self, matr: str, name: str, lecture_id: str) -> dict:
        """
        Add a student to a lecture. Merges the student node and the HEARS relationship.

        Args:
            matr: Student's matriculation number.
            name: Student's name.
            lecture_id: The ID of the lecture.

        Returns:
            The student record as a dictionary (with 'name' and 'matr'), or an empty dict if not created.
        """
        rows = self._query(
            """
            MERGE (s:Student {matriculationNumber: $matr})
            ON CREATE SET s.name = $name
            WITH s
            MATCH (l:Lecture {id: $lid})
            MERGE (s)-[:HEARS]->(l)
            RETURN s.name AS name, s.matriculationNumber AS matr
            """,
            {"matr": matr, "name": name, "lid": lecture_id},
        )
        return rows[0] if rows else {}

    def update_participant(
        self, old_matr: str, new_name: str, new_matr: str
    ) -> None:
        """
        Update a student's name and/or matriculation number.

        Args:
            old_matr: The current matriculation number of the student.
            new_name: The new name for the student.
            new_matr: The new matriculation number for the student.
        """
        self._write(
            """
            MATCH (s:Student {matriculationNumber: $oldMatr})
            SET s.name = $newName, s.matriculationNumber = $newMatr
            """,
            {"oldMatr": old_matr, "newName": new_name, "newMatr": new_matr},
        )

    def search_lectures(self, search: str) -> list[dict]:
        """
        Search for lectures and their related professors and exams using a flexible keyword.

        Args:
            search: The search string to match against lecture topic, id, professor names, exam room, or exam date (case-insensitive).

        Returns:
            A list of dictionaries, each containing:
                - topic: The lecture topic
                - lectureId: The lecture id
                - ects: The ECTS credits (if present)
                - professors: List of professor names
                - examDates: List of exam date/room strings (e.g., '2024-06-01 – TBA')
        """
        return self._query(
            """
            MATCH (l:Lecture)
            OPTIONAL MATCH (prof:Professor)-[:TEACHES]->(l)
            OPTIONAL MATCH (l)-[:HAS_EXAM]->(e:Exam)
            WITH l,
                 collect(DISTINCT prof.name) AS professors,
                 collect(DISTINCT e)          AS exams
            WHERE
                toLower(l.topic) CONTAINS toLower($s) OR
                toLower(l.id)    CONTAINS toLower($s) OR
                any(p  IN professors WHERE toLower(p) CONTAINS toLower($s)) OR
                any(ex IN exams    WHERE
                    toLower(coalesce(ex.room, '')) CONTAINS toLower($s) OR
                    coalesce(ex.date, '')  CONTAINS $s
                )
            RETURN
                l.topic  AS topic,
                l.id     AS lectureId,
                l.ects   AS ects,
                professors,
                [ex IN exams | ex.date + ' – ' + coalesce(ex.room, 'TBA')] AS examDates
            ORDER BY l.topic
            """,
            {"s": search},
        )

    def search_students(self, query: str) -> list[dict]:
        """
        Search for students by name (case-insensitive substring match) or exact matriculation number.

        Args:
            query: The search string. If it contains only digits, matches matriculation number exactly; otherwise, matches name substring (case-insensitive).

        Returns:
            A list of dictionaries, each with 'name' and 'matr' (matriculation number) for a student.
        """
        return self._query(
            """
            MATCH (s:Student)
            WHERE toLower(s.name) CONTAINS toLower($q)
               OR s.matriculationNumber = $q
            RETURN s.name AS name, s.matriculationNumber AS matr
            ORDER BY s.name
            """,
            {"q": query},
        )

    def get_ungraded_exams(self, matr: str) -> list[dict]:
        """
        Retrieve all exams for a student that have not yet been graded.

        Args:
            matr: The matriculation number of the student.

        Returns:
            A list of dictionaries, each containing:
                - examEid: The element ID of the exam
                - lecture: The lecture topic
                - lectureId: The lecture ID
                - date: The exam date
                - room: The exam room (or 'TBA' if missing)
                - note: Any exam note (or empty string)
                - examiner: The professor's name (or '-' if none)
        """
        return self._query(
            """
            MATCH (s:Student {matriculationNumber: $matr})-[:REGISTERS]->(e:Exam)
            WHERE NOT (s)-[:HAS_GRADE]->(e)
            MATCH (l:Lecture)-[:HAS_EXAM]->(e)
            OPTIONAL MATCH (prof:Professor)-[:EXAMINES]->(e)
            RETURN
                elementId(e)                     AS examEid,
                l.topic                          AS lecture,
                l.id                             AS lectureId,
                e.date                           AS date,
                coalesce(e.room,  'TBA')         AS room,
                coalesce(e.note,  '')            AS note,
                coalesce(prof.name, '-')         AS examiner
            ORDER BY e.date
            """,
            {"matr": matr},
        )

    def get_graded_exams(self, matr: str) -> list[dict]:
        """
        Retrieve all graded exams for a student, including lecture and exam details.

        Args:
            matr: The matriculation number of the student.

        Returns:
            A list of dictionaries, each containing:
                - lecture: The lecture topic
                - date: The exam date
                - room: The exam room (or 'TBA' if missing)
                - grade: The assigned grade
        """
        return self._query(
            """
            MATCH (s:Student {matriculationNumber: $matr})-[g:HAS_GRADE]->(e:Exam)
            MATCH (l:Lecture)-[:HAS_EXAM]->(e)
            RETURN
                l.topic                  AS lecture,
                e.date                   AS date,
                coalesce(e.room, 'TBA')  AS room,
                g.grade                  AS grade
            ORDER BY e.date
            """,
            {"matr": matr},
        )

    def assign_grade(self, matr: str, exam_eid: str, grade: int) -> None:
        """
        Assign a grade to a student for a specific exam, if not already graded.

        Args:
            matr: The matriculation number of the student.
            exam_eid: The Neo4j element ID of the exam node (from elementId()).
            grade: The grade to assign.
        """
        self._write(
            """
            MATCH (s:Student {matriculationNumber: $matr})
                  -[:REGISTERS]->(e:Exam)
            WHERE elementId(e) = $eid
              AND NOT (s)-[:HAS_GRADE]->(e)
            CREATE (s)-[:HAS_GRADE {grade: $grade}]->(e)
            """,
            {"matr": matr, "eid": exam_eid, "grade": grade},
        )

    def create_notification(
        self,
        node_type: str,
        node_id: str,
        node_properties: dict,
        reason: str,
    ) -> None:
        """
        Create a Notification node in the database for auditing or tracking changes.

        Args:
            node_type: The type of the affected node (e.g., 'Student', 'Lecture').
            node_id: The unique identifier of the affected node (e.g., matriculation number).
            node_properties: A dictionary of properties of the affected node (will be JSON-encoded).
            reason: The reason for the notification (e.g., 'Deleted by admin').
        """
        self._write(
            """
            CREATE (:Notification {
                nodeType:       $nodeType,
                nodeId:         $nodeId,
                nodeProperties: $nodeProperties,
                reason:         $reason,
                deletedAt:      $deletedAt
            })
            """,
            {
                "nodeType":       node_type,
                "nodeId":         node_id,
                "nodeProperties": json.dumps(node_properties),
                "reason":         reason,
                "deletedAt":      datetime.now().isoformat(timespec="seconds"),
            },
        )

    def delete_student(self, matr: str) -> None:
        """
        Delete a student node and all its relationships from the database.

        Args:
            matr: The matriculation number of the student to delete.
        """
        self._write(
            "MATCH (s:Student {matriculationNumber: $matr}) DETACH DELETE s",
            {"matr": matr},
        )

    def get_all_people(self) -> list[dict]:
        """
        Retrieve all people in the database who are either students or professors.

        Returns:
            A list of dictionaries, each with:
                - name: The person's name
                - role: Either 'Student' or 'Professor'
        """
        return self._query(
            """
            MATCH (p) WHERE p:Student OR p:Professor
            RETURN p.name AS name, labels(p)[0] AS role
            ORDER BY role, p.name
            """
        )

    def get_classmates(self, name_a: str, name_b: str) -> list[dict]:
        """
        Find lectures where two students are classmates (both attend the same lecture).

        Args:
            name_a: Name of the first student.
            name_b: Name of the second student.

        Returns:
            A list of dictionaries, each with:
                - lecture: The lecture topic
                - lectureId: The lecture ID
        """
        return self._query(
            """
            MATCH (a:Student {name: $nameA})-[:HEARS]->(l:Lecture)
                  <-[:HEARS]-(b:Student {name: $nameB})
            RETURN l.topic AS lecture, l.id AS lectureId
            ORDER BY l.topic
            """,
            {"nameA": name_a, "nameB": name_b},
        )

    def get_colleagues(self, name_a: str, name_b: str) -> list[dict]:
        """
        Find lectures where two professors are colleagues (both teach the same lecture).

        Args:
            name_a: Name of the first professor.
            name_b: Name of the second professor.

        Returns:
            A list of dictionaries, each with:
                - lecture: The lecture topic
                - lectureId: The lecture ID
        """
        return self._query(
            """
            MATCH (a:Professor {name: $nameA})-[:TEACHES]->(l:Lecture)
                  <-[:TEACHES]-(b:Professor {name: $nameB})
            RETURN l.topic AS lecture, l.id AS lectureId
            ORDER BY l.topic
            """,
            {"nameA": name_a, "nameB": name_b},
        )

    def get_teacher_student(self, name_a: str, name_b: str) -> list[dict]:
        """
        Find lectures where one person is the teacher (professor) and the other is the student (attendee).

        This method works regardless of which argument is the professor and which is the student; it will return all lectures
        where one teaches and the other attends.

        Args:
            name_a: Name of the first person (professor or student).
            name_b: Name of the second person (professor or student).

        Returns:
            A list of dictionaries, each with:
                - teacher: The professor's name
                - student: The student's name
                - lecture: The lecture topic
                - lectureId: The lecture ID
        """
        return self._query(
            """
            MATCH (prof:Professor)-[:TEACHES]->(l:Lecture)<-[:HEARS]-(stu:Student)
            WHERE (prof.name = $nameA AND stu.name = $nameB)
               OR (prof.name = $nameB AND stu.name = $nameA)
            RETURN prof.name AS teacher, stu.name AS student,
                   l.topic   AS lecture,  l.id     AS lectureId
            ORDER BY l.topic
            """,
            {"nameA": name_a, "nameB": name_b},
        )

    def get_all_nodes(self) -> list[dict]:
        """
        Retrieve all nodes in the database that are students, professors, lectures, or exams.

        Returns:
            A list of dictionaries, each with:
                - eid: The Neo4j element ID of the node
                - label: The node's label (e.g., 'Student', 'Professor', 'Lecture', 'Exam')
                - displayName: A human-readable name for the node (name, topic, id, date, or elementId)
        """
        return self._query(
            """
            MATCH (n)
            WHERE n:Student OR n:Professor OR n:Lecture OR n:Exam
            RETURN
                elementId(n)                                              AS eid,
                labels(n)[0]                                              AS label,
                coalesce(n.name, n.topic, n.id, n.date, elementId(n))    AS displayName
            ORDER BY label, displayName
            """
        )

    def find_paths(self, eid_a: str, eid_b: str, max_depth: int) -> list:
        """
        Find all paths between two nodes up to a given maximum depth.

        Args:
            eid_a: The Neo4j element ID of the start node.
            eid_b: The Neo4j element ID of the end node.
            max_depth: The maximum path length to search (inclusive).

        Returns:
            A list of neo4j.Record objects, each with:
                - path: The Path object representing the connection between nodes
                - pathLength: The length of the path (number of relationships)
        """
        return self._path_records(
            f"""
            MATCH path = (a)-[*1..{max_depth}]-(b)
            WHERE elementId(a) = $eidA AND elementId(b) = $eidB
            RETURN path, length(path) AS pathLength
            ORDER BY pathLength ASC
            LIMIT 30
            """,
            {"eidA": eid_a, "eidB": eid_b},
        )

    def get_notifications(self) -> list[dict]:
        """
        Retrieve all deletion notifications recorded in the database.

        Returns:
            A list of dictionaries, each containing:
                - nodeType: The type of the deleted node (e.g., 'Student', 'Lecture').
                - nodeId: The unique identifier of the deleted node (e.g., matriculation number).
                - nodeProperties: A JSON-encoded dictionary of the node's properties at deletion time.
                - reason: The reason for deletion (e.g., 'Deleted by admin').
                - deletedAt: The ISO timestamp when the deletion occurred.
        """
        return self._query(
            """
            MATCH (n:Notification)
            RETURN
                n.nodeType       AS nodeType,
                n.nodeId         AS nodeId,
                n.nodeProperties AS nodeProperties,
                n.reason         AS reason,
                n.deletedAt      AS deletedAt
            ORDER BY n.deletedAt DESC
            """
        )
