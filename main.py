"""University Neo4j Application - Streamlit UI (frontend only)."""

import json
import os

from dotenv import load_dotenv
import streamlit as st

from db import Database, path_to_readable


load_dotenv()
_DEFAULT_URI  = os.getenv("NEO4J_URI", "bolt://localhost:7687")
_DEFAULT_USER = os.getenv("NEO4J_USER", "neo4j")
_DEFAULT_PWD  = os.getenv("NEO4J_PASSWORD", "")

st.set_page_config(
    page_title="University Neo4j App",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="expanded",
)

@st.cache_resource
def _get_db(uri: str, user: str, password: str) -> Database:
    """
    Create and return a cached Database instance for the given connection settings.
    Args:
        uri: The Neo4j database URI.
        user: The database username.
        password: The database password.
    Returns:
        Database instance.
    """
    return Database(uri, user, password)


def db() -> Database | None:
    """
    Return a cached Database instance for the current connection settings.
    Returns:
        Database instance or None if connection fails.
    """
    uri  = st.session_state.get("neo4j_uri",  _DEFAULT_URI)
    user = st.session_state.get("neo4j_user", _DEFAULT_USER)
    pwd  = st.session_state.get("neo4j_pwd",  _DEFAULT_PWD)
    try:
        return _get_db(uri, user, pwd)
    except Exception as exc:
        st.error(f"Connection error: {exc}")
        return None


def call(fn, *args, **kwargs):
    """
    Call a Database method and handle exceptions as Streamlit errors.
    Args:
        fn: The Database method to call.
        *args: Positional arguments for the method.
        **kwargs: Keyword arguments for the method.
    Returns:
        The result of the Database method, or None if an error occurs.
    """
    d = db()
    if d is None:
        return None
    try:
        return fn(d, *args, **kwargs)
    except Exception as exc:
        st.error(f"{exc}")
        return None


with st.sidebar:
    st.title("University DB")
    st.caption("Neo4j Graph Database App")
    st.divider()

    with st.expander("Connection Settings"):
        st.text_input("URI",      value=_DEFAULT_URI,  key="neo4j_uri")
        st.text_input("Username", value=_DEFAULT_USER, key="neo4j_user")
        st.text_input("Password", value=_DEFAULT_PWD,  type="password", key="neo4j_pwd")
        if st.button("Test Connection", use_container_width=True):
            if db() is not None:
                st.success("Connected")

    st.divider()
    page = st.radio(
        "Navigation",
        options=[
            "Lecture Participants",
            "Search Lectures",
            "Grade Students",
            "Delete Student",
            "People Connection",
            "Find All Paths",
            "Notifications",
        ],
        label_visibility="collapsed",
    )


if page == "Lecture Participants":
    """
    Page for viewing, adding, and editing lecture participants.
    """
    st.header("Lecture Participants")
    st.caption("View, add, or edit participants for a specific lecture.")

    lectures = call(Database.get_lectures) or []
    if not lectures:
        st.warning("No lectures found. Check your database connection.")
        st.stop()

    lec_map     = {f"{l['topic']}  ({l['id']})": l["id"] for l in lectures}
    chosen_label = st.selectbox("Select a Lecture", list(lec_map.keys()))
    lid          = lec_map[chosen_label]

    participants = call(Database.get_lecture_participants, lid) or []

    st.subheader(f"Enrolled students - {len(participants)}")
    if participants:
        st.dataframe(
            participants,
            column_config={"name": "Name", "matr": "Matriculation №"},
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No students enrolled in this lecture yet.")

    st.divider()
    tab_add, tab_edit = st.tabs(["Add Participant", "Edit Participant"])

    with tab_add:
        col1, col2 = st.columns(2)
        with col1:
            add_name = st.text_input("Student Name", key="add_name")
        with col2:
            add_matr = st.text_input("Matriculation Number", key="add_matr")

        if st.button("Add to Lecture", type="primary"):
            if not add_name or not add_matr:
                st.warning("Both name and matriculation number are required.")
            else:
                res = call(Database.add_participant, add_matr, add_name, lid)
                if res:
                    st.success(
                        f"{res['name']} ({res['matr']}) enrolled successfully."
                    )
                    st.rerun()

    with tab_edit:
        if not participants:
            st.info("No participants to edit.")
        else:
            part_map  = {f"{p['name']}  ({p['matr']})": p for p in participants}
            sel_label = st.selectbox("Select Student to Edit", list(part_map.keys()))
            sel       = part_map[sel_label]

            col1, col2 = st.columns(2)
            with col1:
                new_name = st.text_input(
                    "Name", value=sel["name"], key=f"edit_name_{sel['matr']}"
                )
            with col2:
                new_matr = st.text_input(
                    "Matriculation Number",
                    value=sel["matr"],
                    key=f"edit_matr_{sel['matr']}",
                )

            if st.button("Save Changes", type="primary"):
                call(Database.update_participant, sel["matr"], new_name, new_matr)
                st.success("Participant updated.")
                st.rerun()


elif page == "Search Lectures":
    """
    Page for searching lectures by various criteria.
    """
    st.header("Search Lectures")
    st.caption(
        "Search by professor name, lecture ID, topic, exam room, or exam date."
    )

    query_str = st.text_input(
        "Search", placeholder="e.g.  Josef  |  351.011  |  HS 10  |  2026-01-20"
    )

    if query_str:
        results = call(Database.search_lectures, query_str) or []

        if results:
            st.success(f"Found {len(results)} lecture(s).")
            for r in results:
                with st.container(border=True):
                    c1, c2, c3 = st.columns([3, 1, 1])
                    c1.markdown(f"**{r['topic']}**")
                    c2.markdown(f"ID: `{r['lectureId']}`")
                    c3.markdown(f"ECTS: **{r['ects'] or '-'}**")
                    st.markdown(
                        "**Professors:** "
                        + (", ".join(r["professors"]) if r["professors"] else "-")
                    )
                    if r["examDates"]:
                        st.markdown("**Exams:** " + " | ".join(r["examDates"]))
        else:
            st.info("No lectures match your search.")


elif page == "Grade Students":
    """
    Page for searching students and assigning grades for exams.
    """
    st.header("Grade Students for Exams")
    st.caption(
        "Search for a student and assign grades. "
        "Only exams the student is **registered** for can be graded."
    )

    search = st.text_input("Search Student (name or matriculation number)")

    if search:
        students = call(Database.search_students, search) or []

        if not students:
            st.info("No students found.")
        else:
            stu_map   = {f"{s['name']}  ({s['matr']})": s["matr"] for s in students}
            sel_label = st.selectbox("Select Student", list(stu_map.keys()))
            matr      = stu_map[sel_label]

            ungraded = call(Database.get_ungraded_exams, matr) or []
            graded   = call(Database.get_graded_exams,   matr) or []

            col_a, col_b = st.columns(2)

            with col_a:
                st.subheader("Registered – Not Yet Graded")
                if not ungraded:
                    st.info("All registered exams have been graded.")
                else:
                    for exam in ungraded:
                        with st.container(border=True):
                            st.markdown(
                                f"**{exam['lecture']}** (`{exam['lectureId']}`)"
                            )
                            st.caption(
                                f"Date: {exam['date']} | Room: {exam['room']} "
                                f"| Examiner: {exam['examiner']}"
                            )
                            if exam["note"]:
                                st.caption(f"Note: {exam['note']}")
                            grade_val = st.selectbox(
                                "Grade (1 = best, 5 = fail)",
                                options=[1, 2, 3, 4, 5],
                                key=f"grade_{exam['examEid']}",
                            )
                            if st.button(
                                "Assign Grade",
                                key=f"btn_{exam['examEid']}",
                            ):
                                call(
                                    Database.assign_grade,
                                    matr, exam["examEid"], grade_val,
                                )
                                st.success(f"Grade {grade_val} assigned.")
                                st.rerun()

            with col_b:
                st.subheader("Already Graded")
                if graded:
                    st.dataframe(
                        [
                            {
                                "Lecture": g["lecture"],
                                "Date":    g["date"],
                                "Room":    g["room"],
                                "Grade":   g["grade"],
                            }
                            for g in graded
                        ],
                        use_container_width=True,
                        hide_index=True,
                    )
                else:
                    st.info("No graded exams yet.")


elif page == "Delete Student":
    """
    Page for deleting a student and creating a notification node for audit.
    """
    st.header("Delete Student")
    st.caption(
        "Delete a student by matriculation number or name. "
        "A **Notification** node is automatically created as an audit record."
    )

    search_val = st.text_input(
        "Search Student (name or matriculation number)",
        placeholder="e.g.  Luca  or  k12355001"
    )

    if search_val:
        students = call(Database.search_students, search_val) or []

        if not students:
            st.info("No students found.")
        else:
            st.dataframe(
                students,
                column_config={"name": "Name", "matr": "Matriculation №"},
                use_container_width=True,
                hide_index=True,
            )

            stu_map        = {f"{s['name']}  ({s['matr']})": s for s in students}
            to_delete_lbl  = st.selectbox("Select Student to Delete", list(stu_map.keys()))
            to_delete      = stu_map[to_delete_lbl]

            reason = st.text_area(
                "Reason for Deletion *",
                placeholder="e.g. Student withdrew from the programme.",
            )

            if st.button("Delete Student", type="primary"):
                if not reason.strip():
                    st.warning("Please provide a reason for deletion.")
                else:
                    call(
                        Database.create_notification,
                        "Student", to_delete["matr"], to_delete, reason,
                    )
                    call(Database.delete_student, to_delete["matr"])
                    st.success(
                        f"Student **{to_delete['name']}** deleted. "
                        "Notification recorded."
                    )
                    st.rerun()


elif page == "People Connection":
    """
    Page for finding connections between two people (classmates, colleagues, teacher-student).
    """
    st.header("Connection Between Two People")
    st.caption(
        "**Classmates** = two students enrolled in the same lecture.  \n"
        "**Colleagues** = two professors who teach the same lecture.  \n"
        "**Teacher -> Student** = a professor teaches a lecture the student hears."
    )

    all_people = call(Database.get_all_people) or []
    if not all_people:
        st.warning("No people found in the database.")
        st.stop()

    people_opts = [f"{p['name']}  ({p['role']})" for p in all_people]

    col1, col2 = st.columns(2)
    with col1:
        lbl_a = st.selectbox("Person A", people_opts, key="pa")
    with col2:
        lbl_b = st.selectbox("Person B", people_opts, key="pb",
                             index=min(1, len(people_opts) - 1))

    name_a = lbl_a.split("  (")[0]
    name_b = lbl_b.split("  (")[0]

    if st.button("Check Connection", type="primary"):
        if name_a == name_b:
            st.warning("Please select two different people.")
        else:
            classmates      = call(Database.get_classmates,      name_a, name_b) or []
            colleagues      = call(Database.get_colleagues,      name_a, name_b) or []
            teacher_student = call(Database.get_teacher_student, name_a, name_b) or []

            found = False

            if classmates:
                found = True
                st.success(f"{name_a} and {name_b} are classmates!")
                st.markdown("They share the following lecture(s):")
                for c in classmates:
                    st.markdown(f"- {c['lecture']} `{c['lectureId']}`")

            if colleagues:
                found = True
                st.success(f"{name_a} and {name_b} are colleagues!")
                st.markdown("They co-teach the following lecture(s):")
                for c in colleagues:
                    st.markdown(f"- {c['lecture']} `{c['lectureId']}`")

            if teacher_student:
                found = True
                teacher = teacher_student[0]["teacher"]
                student = teacher_student[0]["student"]
                st.success(
                    f"{teacher} is a teacher of {student}!"
                )
                st.markdown("Shared lecture(s) - taught by one, heard by the other:")
                for t in teacher_student:
                    st.markdown(f"- {t['lecture']} `{t['lectureId']}`")

            if not found:
                st.info(
                    f"{name_a} and {name_b} have no direct connection."
                )


elif page == "Find All Paths":
    """
    Page for finding all paths between any two nodes in the graph.
    """
    st.header("Find All Paths Between Two Nodes")
    st.caption(
        "Works with **any** node type. Paths are sorted from shortest to longest "
        "(max depth configurable, max 30 results)."
    )

    all_nodes = call(Database.get_all_nodes) or []
    if not all_nodes:
        st.warning("No nodes found. Check your database connection.")
        st.stop()

    node_opts = {f"[{n['label']}] {n['displayName']}": n["eid"] for n in all_nodes}
    opt_list  = list(node_opts.keys())

    col1, col2 = st.columns(2)
    with col1:
        node_a_lbl = st.selectbox("Node A", opt_list, key="na")
    with col2:
        node_b_lbl = st.selectbox("Node B", opt_list, key="nb",
                                  index=min(1, len(opt_list) - 1))

    eid_a     = node_opts[node_a_lbl]
    eid_b     = node_opts[node_b_lbl]
    max_depth = st.slider("Maximum path depth", min_value=1, max_value=10, value=7)

    if st.button("Find Paths", type="primary"):
        if eid_a == eid_b:
            st.warning("Please select two different nodes.")
        else:
            with st.spinner("Searching for paths…"):
                records = call(Database.find_paths, eid_a, eid_b, max_depth) or []

            if not records:
                st.info("No paths found between these two nodes.")
            else:
                st.success(f"Found {len(records)} path(s).")
                for i, record in enumerate(records, 1):
                    path     = record["path"]
                    path_len = record["pathLength"]
                    with st.container(border=True):
                        st.markdown(f"**Path {i}** - length {path_len}")
                        st.markdown(path_to_readable(path))


elif page == "Notifications":
    """
    Page for viewing the audit log of all deletion notifications.
    """
    st.header("Deletion Notifications")
    st.caption("Audit log of all deletion events recorded in the database.")

    notifications = call(Database.get_notifications) or []

    if not notifications:
        st.info("No deletion notifications recorded yet.")
    else:
        for notif in notifications:
            with st.container(border=True):
                c1, c2 = st.columns([3, 1])
                c1.markdown(f"{notif['nodeType']} - `{notif['nodeId']}`")
                c2.markdown(f"{notif['deletedAt']}")
                props = notif.get("nodeProperties")
                if props:
                    try:
                        st.json(json.loads(props), expanded=False)
                    except Exception:
                        st.code(props)
                st.markdown(f"**Reason:** {notif['reason']}")
