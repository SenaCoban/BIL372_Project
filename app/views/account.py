"""Account screen (Sena): my profile and the members of a home."""
import streamlit as st

from common import current_user, page_header, pick_home, show_db_error, show_steps
from services import user_store

page_header("Account")
user = current_user()

# Result of the last action, kept over the page refresh (see below)
result = st.session_state.pop("account_result", None)
if result:
    st.success(result["message"])
    if result["steps"]:
        show_steps(result["steps"])

# --- Profile ---------------------------------------------------------------------
st.subheader("Profile")
profile = user_store.get_profile(user["user_id"])
phone_now = profile["phone"] if isinstance(profile["phone"], str) else ""
with st.form("profile"):
    col1, col2 = st.columns(2)
    first_name = col1.text_input("First name", value=profile["first_name"])
    last_name = col2.text_input("Last name", value=profile["last_name"])
    phone = st.text_input("Phone", value=phone_now)
    st.text_input("Email", value=profile["email"], disabled=True)
    saved = st.form_submit_button("Save profile", type="primary")

if saved:
    try:
        user_store.update_profile(user["user_id"], first_name, last_name, phone)
        # The sidebar shows the name from the session
        st.session_state["user"]["name"] = f"{first_name.strip()} {last_name.strip()}"
        st.session_state["account_result"] = {"message": "Profile saved.", "steps": None}
        st.rerun()
    except Exception as e:
        show_db_error(e)

# --- Home members ----------------------------------------------------------------
home = pick_home()
home_id = int(home["home_id"])
st.subheader(f"Home members · {home['district']}, {home['city']}")

members = user_store.list_members(home_id)
st.dataframe(
    members[["name", "email", "member_role"]].rename(
        columns={"name": "Name", "email": "Email", "member_role": "Role"}),
    hide_index=True,
    width="stretch",
)

if home["member_role"] != "owner":
    st.caption("Only owners can add members, change roles or remove members.")
    st.stop()


def run(action, message, *args, on_success=None):
    """Run a member transaction. On success refresh the page and show the result at the top."""
    steps = []
    try:
        action(*args, steps)
        if on_success:
            on_success()
        st.session_state["account_result"] = {"message": message, "steps": steps}
        st.rerun()
    except Exception as e:
        show_db_error(e)
        show_steps(steps)


roles = ["member", "guest", "owner"]
member_labels = {
    int(r["user_id"]): f"{r['name']} · {r['email']} · {r['member_role']}"
    for _, r in members.iterrows()
}

st.markdown("**Add a member**")
with st.form("add_member"):
    email = st.text_input("Email of an existing SmartAir user")
    new_role = st.selectbox("Role", roles, key="add_role")
    add = st.form_submit_button("Add member")
if add:
    run(user_store.add_member, "Member added.", user["user_id"], home_id, email, new_role)

st.markdown("**Change a role**")
with st.form("change_role"):
    member_id = st.selectbox("Member", list(member_labels), format_func=lambda i: member_labels[i],
                             key="role_member")
    role = st.selectbox("New role", roles, key="role_new")
    change = st.form_submit_button("Change role")
if change:
    run(user_store.change_member_role, "Role changed.", user["user_id"], home_id, member_id, role)

st.markdown("**Remove a member**")
with st.form("remove_member"):
    remove_id = st.selectbox("Member", list(member_labels), format_func=lambda i: member_labels[i],
                             key="remove_member_id")
    remove = st.form_submit_button("Remove member")
if remove:
    # Leaving a home: the sidebar home list changes, so forget the selected position
    leaving = remove_id == user["user_id"]
    run(user_store.remove_member, "Member removed.", user["user_id"], home_id, remove_id,
        on_success=(lambda: st.session_state.pop("home_index", None)) if leaving else None)
