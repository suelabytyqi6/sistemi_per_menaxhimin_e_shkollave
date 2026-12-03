let currentUser = null;
let latestLoginQrToken = "";

function showAlert(message, isError = false) {
  const box = document.getElementById("alert-box");
  box.textContent = message;
  box.className = `alert ${isError ? "alert-error" : "alert-success"}`;
  box.classList.remove("hidden");
}

function hideAlert() {
  document.getElementById("alert-box").classList.add("hidden");
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
}

async function apiFetch(url, options = {}) {
  const opts = {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  };
  const res = await fetch(url, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Gabim HTTP ${res.status}`);
  }
  return data;
}

function updateRoleVisibility(user) {
  const authSection = document.getElementById("auth-section");
  const appSection = document.getElementById("app-section");
  const badge = document.getElementById("user-badge");
  const logoutBtn = document.getElementById("btn-logout");

  const staffPanel = document.getElementById("staff-panel");
  const adminPanel = document.getElementById("admin-panel");
  const studentOnlyEls = document.querySelectorAll(".role-student-only");
  const staffOnlyEls = document.querySelectorAll(".role-staff-only");
  const adminOnlyEls = document.querySelectorAll(".role-admin-only");

  if (!user) {
    setActiveDashboardPage("overview");
    authSection.classList.remove("hidden");
    appSection.classList.add("hidden");
    logoutBtn.classList.add("hidden");
    staffOnlyEls.forEach((el) => el.classList.add("hidden"));
    adminOnlyEls.forEach((el) => el.classList.add("hidden"));
    badge.textContent = "I paidentifikuar";
    badge.className = "badge badge-muted";
    return;
  }

  authSection.classList.add("hidden");
  appSection.classList.remove("hidden");
  logoutBtn.classList.remove("hidden");
  badge.textContent = `${user.full_name} (${user.role})`;
  badge.className = "badge badge-active";

  const isAdmin = user.role === "admin";
  const isTeacher = user.role === "teacher";
  const isStudent = user.role === "student";

  staffPanel.classList.toggle("hidden", !(isAdmin || isTeacher));
  adminPanel.classList.toggle("hidden", !isAdmin);
  studentOnlyEls.forEach((el) => el.classList.toggle("hidden", !isStudent));
  staffOnlyEls.forEach((el) => el.classList.toggle("hidden", !(isAdmin || isTeacher)));
  adminOnlyEls.forEach((el) => el.classList.toggle("hidden", !isAdmin));
  setActiveDashboardPage("overview");
}

function populateSelect(selectEl, items, valueKey, labelBuilder, includeBlankLabel = null) {
  if (!selectEl) return;
  selectEl.innerHTML = "";
  if (includeBlankLabel !== null) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = includeBlankLabel;
    selectEl.appendChild(opt);
  }
  items.forEach((item) => {
    const opt = document.createElement("option");
    opt.value = item[valueKey];
    opt.textContent = labelBuilder(item);
    selectEl.appendChild(opt);
  });
}

function renderPortalOverview(data) {
  const students = data.students || [];
  const classes = data.classes || [];
  const subjects = data.subjects || [];

  document.getElementById("stat-students").textContent = students.length;
  document.getElementById("stat-classes").textContent = classes.length;
  document.getElementById("stat-subjects").textContent = subjects.length;

  populateSelect(
    document.getElementById("grade-student-select"),
    students,
    "id",
    (s) => `${s.full_name} (${s.student_code})`
  );
  populateSelect(
    document.getElementById("att-manual-student-select"),
    students,
    "id",
    (s) => `${s.full_name} (${s.student_code})`
  );
  populateSelect(
    document.getElementById("link-student-select"),
    students,
    "id",
    (s) => `${s.full_name} (${s.student_code})`
  );
  populateSelect(
    document.getElementById("sig-student-select"),
    students,
    "id",
    (s) => `${s.full_name} (${s.student_code})`
  );

  populateSelect(
    document.getElementById("grade-subject-select"),
    subjects,
    "id",
    (sub) => `${sub.subject_name} (${sub.code})`
  );
  populateSelect(
    document.getElementById("syl-subject-select"),
    subjects,
    "id",
    (sub) => `${sub.subject_name} (${sub.code})`
  );
  populateSelect(
    document.getElementById("att-subject-select"),
    subjects,
    "id",
    (sub) => `${sub.subject_name} (${sub.code})`,
    "-- Pa lëndë specifike --"
  );
  populateSelect(
    document.getElementById("cancel-subject-select"),
    subjects,
    "id",
    (sub) => `${sub.subject_name} (${sub.code})`,
    "-- Të gjitha --"
  );

  populateSelect(
    document.getElementById("att-class-select"),
    classes,
    "id",
    (c) => `${c.name} (${c.academic_year})`
  );
  populateSelect(
    document.getElementById("homework-class-select"),
    classes,
    "id",
    (c) => `${c.name} (${c.academic_year})`
  );
  populateSelect(
    document.getElementById("homework-subject-select"),
    subjects,
    "id",
    (sub) => `${sub.subject_name} (${sub.code})`
  );
  populateSelect(
    document.getElementById("att-manual-class-select"),
    classes,
    "id",
    (c) => `${c.name} (${c.academic_year})`
  );
  populateSelect(
    document.getElementById("cancel-class-select"),
    classes,
    "id",
    (c) => `${c.name} (${c.academic_year})`
  );
  populateSelect(
    document.getElementById("syl-class-select"),
    classes,
    "id",
    (c) => `${c.name} (${c.academic_year})`,
    "-- Për të gjitha klasat --"
  );
  populateSelect(
    document.getElementById("schedule-class-select"),
    classes,
    "id",
    (c) => `${c.name} (${c.academic_year})`
  );
  populateSelect(
    document.getElementById("schedule-subject-select"),
    subjects,
    "id",
    (sub) => `${sub.subject_name} (${sub.code})`
  );
  populateSelect(
    document.getElementById("admin-student-class-select"),
    classes,
    "id",
    (c) => `${c.name} (${c.academic_year})`,
    "-- Pa klasë --"
  );

  // Notat
  const gradesTbody = document.getElementById("grades-tbody");
  gradesTbody.innerHTML =
    (data.grades || [])
      .map(
        (g) => `
      <tr>
        <td>${g.student_name || ""}</td>
        <td>${g.subject_name || ""}</td>
        <td><strong>${g.grade_value}</strong></td>
        <td>${g.grade_type || ""}</td>
        <td>${g.comment || ""}</td>
        <td>${g.graded_at || ""}</td>
      </tr>`
      )
      .join("") || `<tr><td colspan="6">Nuk ka nota të regjistruara.</td></tr>`;

  // Prezenca
  const attTbody = document.getElementById("attendance-tbody");
  attTbody.innerHTML =
    (data.attendance || [])
      .map(
        (a) => `
      <tr>
        <td>${a.lesson_date || ""}</td>
        <td>${a.student_name || a.student_id}</td>
        <td>${a.class_name || a.class_id}</td>
        <td><strong>${a.status}</strong></td>
        <td>${a.method || "qr"}</td>
      </tr>`
      )
      .join("") || `<tr><td colspan="5">Nuk ka regjistrime prezence.</td></tr>`;

  // Anulimet
  const cancelTbody = document.getElementById("cancellations-tbody");
  cancelTbody.innerHTML =
    (data.cancellations || [])
      .map((c) => {
        const timeRange =
          c.new_start_time || c.new_end_time
            ? `${c.new_start_time || ""} - ${c.new_end_time || ""}`
            : "-";
        return `
        <tr>
          <td>${c.event_date || ""}</td>
          <td>${c.class_name || ""}</td>
          <td>${c.subject_name || "Të gjitha"}</td>
          <td>${c.status || ""}</td>
          <td>${c.reason || ""}</td>
          <td>${timeRange}</td>
        </tr>`;
      })
      .join("") || `<tr><td colspan="6">Nuk ka anulime ose ndryshime orari.</td></tr>`;

  // Planprogramet
  const sylTbody = document.getElementById("syllabi-tbody");
  sylTbody.innerHTML =
    (data.syllabi || [])
      .map(
        (s) => `
      <tr>
        <td>${s.subject_name || ""}</td>
        <td>${s.class_name || "Të gjitha"}</td>
        <td>${s.academic_year || ""}</td>
        <td><strong>${s.title || ""}</strong></td>
        <td>${s.description || ""}</td>
      </tr>`
      )
      .join("") || `<tr><td colspan="5">Nuk ka planprograme të regjistruara.</td></tr>`;

  // Kalendari
  const calTbody = document.getElementById("calendar-tbody");
  calTbody.innerHTML =
    (data.calendar_events || [])
      .map(
        (ev) => `
      <tr>
        <td><strong>${ev.title || ""}</strong></td>
        <td>${ev.event_type || ""}</td>
        <td>${ev.start_date || ""}</td>
        <td>${ev.end_date || ""}</td>
        <td>${ev.description || ""}</td>
      </tr>`
      )
      .join("") || `<tr><td colspan="5">Nuk ka ngjarje në kalendar.</td></tr>`;
}

function setActiveDashboardPage(pageName) {
  const tabs = Array.from(document.querySelectorAll("[data-dashboard-target]"));
  const pages = Array.from(document.querySelectorAll("[data-dashboard-page]"));
  let activeTab = tabs.find((tab) => tab.dataset.dashboardTarget === pageName);
  if (!activeTab || activeTab.classList.contains("hidden")) {
    pageName = "overview";
    activeTab = tabs.find((tab) => tab.dataset.dashboardTarget === pageName);
  }
  if (!activeTab) return;

  tabs.forEach((tab) => {
    const isActive = tab === activeTab;
    tab.classList.toggle("is-active", isActive);
    tab.setAttribute("aria-pressed", String(isActive));
  });
  pages.forEach((page) => {
    page.classList.toggle("dashboard-page-inactive", page.dataset.dashboardPage !== pageName);
  });
}

function initializeDashboardNavigation() {
  document.querySelectorAll("[data-dashboard-target]").forEach((tab) => {
    tab.addEventListener("click", () => setActiveDashboardPage(tab.dataset.dashboardTarget));
  });
  setActiveDashboardPage("overview");
}

function initializeTableSearch() {
  const collator = new Intl.Collator("sq", { numeric: true, sensitivity: "base" });

  document.querySelectorAll(".table-wrap").forEach((wrapper) => {
    const table = wrapper.querySelector("table");
    const tbody = table?.tBodies[0];
    if (!table || !tbody || wrapper.dataset.searchReady) return;
    wrapper.dataset.searchReady = "true";

    if (tbody.id !== "admin-users-tbody") {
      const toolbar = document.createElement("div");
      toolbar.className = "table-toolbar";

      const search = document.createElement("input");
      search.type = "search";
      search.className = "table-search";
      search.placeholder = "Kërko në tabelë...";
      search.setAttribute("aria-label", "Kërko në këtë tabelë");

      const count = document.createElement("span");
      count.className = "table-row-count";
      count.setAttribute("aria-live", "polite");

      toolbar.append(search, count);
      wrapper.parentNode.insertBefore(toolbar, wrapper);

      function filterRows() {
        const query = search.value.trim().toLocaleLowerCase("sq");
        const rows = Array.from(tbody.rows);
        let total = 0;
        let visible = 0;

        rows.forEach((row) => {
          if (row.querySelector("td[colspan]")) {
            row.hidden = Boolean(query);
            return;
          }

          total += 1;
          const matches = !query || row.textContent.toLocaleLowerCase("sq").includes(query);
          row.hidden = !matches;
          if (matches) visible += 1;
        });

        count.textContent = query ? `${visible} nga ${total} rreshta` : `${total} rreshta`;
      }

      search.addEventListener("input", filterRows);
      new MutationObserver(filterRows).observe(tbody, { childList: true });
      filterRows();
    }

    table.querySelectorAll("thead th").forEach((header, columnIndex) => {
      header.classList.add("sortable-header");
      header.tabIndex = 0;
      header.setAttribute("aria-sort", "none");

      function sortRows() {
        const descending = header.getAttribute("aria-sort") === "ascending";
        table.querySelectorAll("thead th").forEach((item) => item.setAttribute("aria-sort", "none"));
        header.setAttribute("aria-sort", descending ? "descending" : "ascending");

        const rows = Array.from(tbody.rows).filter((row) => !row.querySelector("td[colspan]"));
        rows.sort((left, right) => {
          const leftText = left.cells[columnIndex]?.textContent.trim() || "";
          const rightText = right.cells[columnIndex]?.textContent.trim() || "";
          const order = collator.compare(leftText, rightText);
          return descending ? -order : order;
        });
        tbody.append(...rows);
      }

      header.addEventListener("click", sortRows);
      header.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          sortRows();
        }
      });
    });
  });
}

async function loadNotifications() {
  if (!currentUser) return;
  const data = await apiFetch("/api/notifications");
  const listEl = document.getElementById("notifications-list");
  const items = data.notifications || [];
  document.getElementById("stat-notifications").textContent = items.length;
  if (!items.length) {
    listEl.innerHTML = `<li class="hint">Nuk ka njoftime të reja.</li>`;
    return;
  }
  listEl.innerHTML = items
    .map(
      (n) => `
      <li class="notif-item">
        <div><strong>${n.title}</strong> — ${n.message}</div>
        <div class="notif-meta">${n.created_at} • ${n.event_type}</div>
      </li>`
    )
    .join("");
}

async function loadHomework() {
  if (!currentUser) return;
  const data = await apiFetch("/api/homework");
  const assignments = data.assignments || [];
  const submissions = data.submissions || [];
  const assignmentsTbody = document.getElementById("homework-assignments-tbody");
  const submissionsTbody = document.getElementById("homework-submissions-tbody");
  const assignmentSelect = document.getElementById("homework-assignment-select");

  assignmentsTbody.innerHTML = assignments.map((assignment) => `
    <tr>
      <td>${escapeHtml(assignment.due_date)}</td>
      <td>${escapeHtml(assignment.class_name)}</td>
      <td>${escapeHtml(assignment.subject_name)}</td>
      <td><strong>${escapeHtml(assignment.title)}</strong></td>
      <td>${escapeHtml(assignment.teacher_name || "-")}</td>
      <td>${escapeHtml(assignment.description || "-")}</td>
    </tr>
  `).join("") || `<tr><td colspan="6">Nuk ka detyra të publikuara.</td></tr>`;

  populateSelect(
    assignmentSelect,
    assignments,
    "id",
    (assignment) => `${assignment.title} — ${assignment.class_name} (${assignment.due_date})`,
    "-- Zgjidhni detyrën --"
  );

  const canGrade = ["admin", "teacher"].includes(currentUser.role);
  submissionsTbody.innerHTML = submissions.map((submission) => {
    const gradeControls = canGrade
      ? `<div class="submission-grade">
          <input type="number" min="0" max="100" step="0.01" value="${escapeHtml(submission.score ?? "")}" data-submission-score="${submission.id}" aria-label="Pikët">
          <input type="text" value="${escapeHtml(submission.teacher_feedback || "")}" data-submission-feedback="${submission.id}" aria-label="Përshtypja e mësuesit" placeholder="Përshtypja">
          <button type="button" class="btn btn-primary btn-sm" data-grade-submission="${submission.id}">Ruaj</button>
        </div>`
      : escapeHtml(submission.teacher_feedback || "-");
    return `
      <tr>
        <td>${escapeHtml(submission.assignment_title)}</td>
        <td>${escapeHtml(submission.student_name)}</td>
        <td>${escapeHtml(submission.submitted_at)}</td>
        <td>${escapeHtml(submission.status)}</td>
        <td>${escapeHtml(submission.score ?? "-")}</td>
        <td>${gradeControls}</td>
      </tr>`;
  }).join("") || `<tr><td colspan="6">Nuk ka dorëzime për t'u shfaqur.</td></tr>`;
}

async function loadSignatures() {
  const data = await apiFetch("/api/signatures");
  const tbody = document.getElementById("signatures-tbody");
  tbody.innerHTML =
    (data.signatures || [])
      .map(
        (sig) => `
      <tr>
        <td>${sig.signed_at || ""}</td>
        <td>${sig.signer_name || sig.signer_user_id} (${sig.signer_role})</td>
        <td>${sig.student_code || sig.student_id}</td>
        <td>${sig.document_type || ""}</td>
        <td>${sig.summary_text || ""}</td>
        <td><code>${(sig.signature_hash || "").slice(0, 16)}...</code></td>
      </tr>`
      )
      .join("") || `<tr><td colspan="6">Nuk ka nënshkrime të regjistruara.</td></tr>`;
}

async function loadAdminData() {
  if (!currentUser || currentUser.role !== "admin") return;

  const usersResp = await apiFetch("/api/admin/users");
  const overview = await apiFetch("/api/portal/overview");
  const activeStudents = (usersResp.users || []).filter((u) => u.role === "student" && u.status === "active");
  const activeParents = (usersResp.users || []).filter((u) => u.role === "parent" && u.status === "active");
  const teachers = (usersResp.users || []).filter((u) => u.role === "teacher" && u.status === "active");
  populateSelect(
    document.getElementById("admin-student-user-select"),
    activeStudents,
    "id",
    (student) => `${student.full_name} (${student.email})`,
    "-- Zgjidhni llogarinë e nxënësit --"
  );
  populateSelect(
    document.getElementById("parent-user-select"),
    activeParents,
    "id",
    (parent) => `${parent.full_name} (${parent.email})`,
    "-- Zgjidhni llogarinë e prindit --"
  );
  populateSelect(
    document.getElementById("schedule-teacher-select"),
    teachers,
    "id",
    (teacher) => `${teacher.full_name} (${teacher.email})`
  );

  const schedulesResp = await apiFetch("/api/admin/schedules");
  const dayNames = { Mon: "E hënë", Tue: "E martë", Wed: "E mërkurë", Thu: "E enjte", Fri: "E premte", Sat: "E shtunë" };
  document.getElementById("admin-schedules-tbody").innerHTML =
    (schedulesResp.schedules || []).map((item) => `
      <tr>
        <td>${dayNames[item.day_of_week] || item.day_of_week}</td>
        <td>${item.start_time} - ${item.end_time}</td>
        <td>${item.class_name}</td>
        <td>${item.subject_name}</td>
        <td>${item.teacher_name || "-"}</td>
        <td>${item.room || "-"}</td>
        <td><button type="button" class="btn btn-danger btn-sm" onclick="deleteSchedule(${item.id})">Fshi</button></td>
      </tr>
    `).join("") || `<tr><td colspan="7">Nuk ka orë të planifikuara.</td></tr>`;

  document.getElementById("admin-classes-tbody").innerHTML =
    (overview.classes || []).map((item) => `
      <tr>
        <td>${item.id}</td>
        <td>${item.name}</td>
        <td>${item.academic_year}</td>
        <td><div class="user-actions">
          <button type="button" class="btn btn-secondary btn-sm" onclick="editClass(${item.id}, ${JSON.stringify(item.name)}, ${JSON.stringify(item.academic_year)})">Edito</button>
          <button type="button" class="btn btn-danger btn-sm" onclick="deleteClass(${item.id})">Fshi</button>
        </div></td>
      </tr>
    `).join("") || `<tr><td colspan="4">Nuk ka klasa.</td></tr>`;

  document.getElementById("admin-subjects-tbody").innerHTML =
    (overview.subjects || []).map((item) => `
      <tr>
        <td>${item.id}</td>
        <td>${item.code}</td>
        <td>${item.subject_name}</td>
        <td><div class="user-actions">
          <button type="button" class="btn btn-secondary btn-sm" onclick="editSubject(${item.id}, ${JSON.stringify(item.code)}, ${JSON.stringify(item.subject_name)})">Edito</button>
          <button type="button" class="btn btn-danger btn-sm" onclick="deleteSubject(${item.id})">Fshi</button>
        </div></td>
      </tr>
    `).join("") || `<tr><td colspan="4">Nuk ka lëndë.</td></tr>`;

  document.getElementById("admin-students-tbody").innerHTML =
    (overview.students || []).map((item) => `
      <tr>
        <td>${item.id}</td>
        <td>${item.student_code}</td>
        <td>${item.full_name}</td>
        <td>${item.class_name || "-"}</td>
        <td><div class="user-actions">
          <button type="button" class="btn btn-secondary btn-sm" onclick="editStudent(${item.id}, ${JSON.stringify(item.student_code)}, ${JSON.stringify(item.full_name)}, ${item.class_id || "null"})">Edito</button>
          <button type="button" class="btn btn-danger btn-sm" onclick="deleteStudent(${item.id})">Fshi</button>
        </div></td>
      </tr>
    `).join("") || `<tr><td colspan="5">Nuk ka nxënës.</td></tr>`;
  const usersTbody = document.getElementById("admin-users-tbody");
  window.__adminUsers = usersResp.users || [];
  window.renderAdminUsers = function () {
    const searchEl = document.getElementById("admin-user-search");
    const roleEl = document.getElementById("admin-user-role-filter");
    const statusEl = document.getElementById("admin-user-status-filter");
    const search = (searchEl?.value || "").trim().toLowerCase();
    const role = roleEl?.value || "all";
    const status = statusEl?.value || "all";
    const filtered = window.__adminUsers.filter((u) =>
      (role === "all" || u.role === role)
      && (status === "all" || u.status === status)
      && (!search || u.full_name.toLowerCase().includes(search) || u.email.toLowerCase().includes(search))
    );

    usersTbody.innerHTML = filtered.map((u) => {
      const actions = u.status === "pending"
        ? `
          <button type="button" class="btn btn-primary btn-sm" onclick="approveUser(${u.id})">Prano</button>
          <button type="button" class="btn btn-danger btn-sm" onclick="rejectUser(${u.id})">Refuzo</button>
        `
        : `
          <select data-user-role="${u.id}">
            <option value="student" ${u.role === "student" ? "selected" : ""}>student</option>
            <option value="parent" ${u.role === "parent" ? "selected" : ""}>parent</option>
            <option value="teacher" ${u.role === "teacher" ? "selected" : ""}>teacher</option>
            <option value="admin" ${u.role === "admin" ? "selected" : ""}>admin</option>
          </select>
          <select data-user-status="${u.id}">
            <option value="active" ${u.status === "active" ? "selected" : ""}>active</option>
            <option value="pending" ${u.status === "pending" ? "selected" : ""}>pending</option>
            <option value="suspended" ${u.status === "suspended" ? "selected" : ""}>suspended</option>
          </select>
          <button type="button" class="btn btn-secondary btn-sm" onclick="saveUserStatus(${u.id})">Ruaj</button>
        `;
      return `
      <tr>
        <td>${u.id}</td>
        <td>${u.full_name}</td>
        <td>${u.email}</td>
        <td>${u.role}</td>
        <td><span class="status-pill status-${u.status}">${u.status}</span></td>
        <td><div class="user-actions">${actions}</div></td>
      </tr>`;
    }).join("") || `<tr><td colspan="6">Nuk u gjet asnjë përdorues.</td></tr>`;
  };
  window.renderAdminUsers();

  const pendingCount = (usersResp.users || []).filter((u) => u.status === "pending").length;
  document.getElementById("pending-users-count").textContent =
    `${pendingCount} në pritje`;
}

window.saveUserStatus = async function (userId) {
  try {
    hideAlert();
    const roleEl = document.querySelector(`[data-user-role="${userId}"]`);
    const statusEl = document.querySelector(`[data-user-status="${userId}"]`);
    await apiFetch(`/api/admin/users/${userId}/status`, {
      method: "PATCH",
      body: JSON.stringify({
        role: roleEl ? roleEl.value : undefined,
        status: statusEl ? statusEl.value : "active",
      }),
    });
    showAlert(`Përdoruesi #${userId} u përditësua.`);
    await loadAdminData();
    await refreshAll();
  } catch (err) {
    showAlert(err.message, true);
  }
};

window.approveUser = async function (userId) {
  try {
    hideAlert();
    const result = await apiFetch(`/api/admin/users/${userId}/approve`, {
      method: "POST",
    });
    showAlert(result.message);
    await loadAdminData();
    await refreshAll();
  } catch (err) {
    showAlert(err.message, true);
  }
};

window.rejectUser = async function (userId) {
  if (!window.confirm("Të refuzohet kjo kërkesë dhe të hiqet përdoruesi?")) {
    return;
  }
  try {
    hideAlert();
    const result = await apiFetch(`/api/admin/users/${userId}/reject`, {
      method: "DELETE",
    });
    showAlert(result.message);
    await loadAdminData();
    await refreshAll();
  } catch (err) {
    showAlert(err.message, true);
  }
};

window.editClass = async function (classId, currentName, currentYear) {
  const name = window.prompt("Emri i klasës:", currentName);
  if (name === null) return;
  const academicYear = window.prompt("Viti akademik:", currentYear);
  if (academicYear === null) return;
  const homeroomTeacherId = window.prompt("ID e mësuesit kryesor (0 për pa mësues):", 0);
  if (homeroomTeacherId === null) return;
  try {
    const result = await apiFetch(`/api/admin/classes/${classId}`, {
      method: "PATCH",
      body: JSON.stringify({
        name: name.trim(),
        academic_year: academicYear.trim(),
        homeroom_teacher_id: Number(homeroomTeacherId) || null,
      }),
    });
    showAlert(result.message);
    await loadAdminData();
    await refreshAll();
  } catch (err) {
    showAlert(err.message, true);
  }
};

window.deleteClass = async function (classId) {
  if (!window.confirm("Të fshihet kjo klasë?")) return;
  try {
    const result = await apiFetch(`/api/admin/classes/${classId}`, { method: "DELETE" });
    showAlert(result.message);
    await loadAdminData();
    await refreshAll();
  } catch (err) {
    showAlert(err.message, true);
  }
};

window.editSubject = async function (subjectId, currentCode, currentName) {
  const code = window.prompt("Kodi i lëndës:", currentCode);
  if (code === null) return;
  const subjectName = window.prompt("Emri i lëndës:", currentName);
  if (subjectName === null) return;
  const teacherUserId = window.prompt("ID e mësuesit të lëndës (0 për pa mësues):", 0);
  if (teacherUserId === null) return;
  try {
    const result = await apiFetch(`/api/admin/subjects/${subjectId}`, {
      method: "PATCH",
      body: JSON.stringify({
        code: code.trim(),
        subject_name: subjectName.trim(),
        teacher_user_id: Number(teacherUserId) || null,
      }),
    });
    showAlert(result.message);
    await loadAdminData();
    await refreshAll();
  } catch (err) {
    showAlert(err.message, true);
  }
};

window.deleteSubject = async function (subjectId) {
  if (!window.confirm("Të fshihet kjo lëndë? Të dhënat e lidhura mund të fshihen.")) return;
  try {
    const result = await apiFetch(`/api/admin/subjects/${subjectId}`, { method: "DELETE" });
    showAlert(result.message);
    await loadAdminData();
    await refreshAll();
  } catch (err) {
    showAlert(err.message, true);
  }
};

window.editStudent = async function (studentId, currentCode, currentName, currentClassId) {
  const studentCode = window.prompt("Kodi i nxënësit:", currentCode);
  if (studentCode === null) return;
  const fullName = window.prompt("Emri i nxënësit:", currentName);
  if (fullName === null) return;
  const classId = window.prompt("ID e klasës (0 për pa klasë):", currentClassId || 0);
  if (classId === null) return;
  try {
    const result = await apiFetch(`/api/admin/students/${studentId}`, {
      method: "PATCH",
      body: JSON.stringify({
        student_code: studentCode.trim(),
        full_name: fullName.trim(),
        class_id: Number(classId) || null,
      }),
    });
    showAlert(result.message);
    await loadAdminData();
    await refreshAll();
  } catch (err) {
    showAlert(err.message, true);
  }
};

window.deleteStudent = async function (studentId) {
  if (!window.confirm("Të fshihet ky nxënës? Të dhënat e lidhura mund të fshihen.")) return;
  try {
    const result = await apiFetch(`/api/admin/students/${studentId}`, { method: "DELETE" });
    showAlert(result.message);
    await loadAdminData();
    await refreshAll();
  } catch (err) {
    showAlert(err.message, true);
  }
};

window.deleteSchedule = async function (scheduleId) {
  if (!window.confirm("Të hiqet kjo orë nga orari?")) return;
  try {
    const result = await apiFetch(`/api/admin/schedules/${scheduleId}`, { method: "DELETE" });
    showAlert(result.message);
    await loadAdminData();
  } catch (err) {
    showAlert(err.message, true);
  }
};

async function refreshAll() {
  if (!currentUser) return;
  const overview = await apiFetch("/api/portal/overview");
  renderPortalOverview(overview);
  await loadHomework();
  if (currentUser.role === "admin") {
    const summary = await apiFetch("/api/admin/reports/summary");
    const gradeStat = document.getElementById("stat-grade-average");
    if (gradeStat) gradeStat.textContent = summary.average_grade;
  }
  await loadNotifications();
  await loadSignatures();
  if (currentUser.role === "admin") {
    await loadAdminData();
  }
}

async function initSession() {
  try {
    const meData = await apiFetch("/api/auth/me");
    currentUser = meData.user || null;
    updateRoleVisibility(currentUser);
    if (currentUser) {
      await refreshAll();
    }
  } catch (err) {
    showAlert(err.message, true);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initializeDashboardNavigation();
  initializeTableSearch();

  const todayStr = new Date().toISOString().slice(0, 10);
  const attDateInput = document.getElementById("att-date-input");
  const attManualDate = document.getElementById("att-manual-date");
  const homeworkDueDate = document.getElementById("homework-due-date");
  const themeToggle = document.getElementById("theme-toggle");
  const savedTheme = localStorage.getItem("school-theme");
  const preferredTheme = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";

  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    if (!themeToggle) return;
    const isDark = theme === "dark";
    themeToggle.querySelector(".theme-icon").textContent = isDark ? "☀" : "☾";
    themeToggle.querySelector(".theme-label").textContent = isDark ? "Light" : "Navy";
    themeToggle.setAttribute("aria-label", isDark ? "Kaloni në Light mode" : "Kaloni në Navy mode");
  }

  applyTheme(savedTheme === "dark" || savedTheme === "light" ? savedTheme : preferredTheme);
  if (themeToggle) {
    themeToggle.addEventListener("click", () => {
      const nextTheme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      localStorage.setItem("school-theme", nextTheme);
      applyTheme(nextTheme);
    });
  }
  if (attDateInput) attDateInput.value = todayStr;
  if (attManualDate) attManualDate.value = todayStr;
  if (homeworkDueDate) homeworkDueDate.value = todayStr;

  document.getElementById("btn-report-pdf").addEventListener("click", () => {
    window.open("/api/admin/reports/summary.pdf", "_blank", "noopener");
  });

  document.getElementById("btn-health").addEventListener("click", async () => {
    try {
      const res = await apiFetch("/api/health/db");
      showAlert(`Lidhja me DB OK: ${res.database.db_name} (MySQL ${res.database.version})`);
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const data = await apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(fd.entries())),
      });
      currentUser = data.user;
      updateRoleVisibility(currentUser);
      showAlert(`Mirë se vini, ${currentUser.full_name}!`);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("signup-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const data = await apiFetch("/api/auth/signup", {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(fd.entries())),
      });
      e.target.reset();
      showAlert(data.message);
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("btn-logout").addEventListener("click", async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
      currentUser = null;
      updateRoleVisibility(null);
      showAlert("Jeni shkyqur me sukses.");
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("btn-qr-create").addEventListener("click", async () => {
    try {
      hideAlert();
      const data = await apiFetch("/api/auth/qr/create", { method: "POST" });
      latestLoginQrToken = data.qr_token;
      document.getElementById("qr-login-token").textContent = data.qr_token;
      document.getElementById("qr-login-expiry").textContent = data.expires_at;
      document.getElementById("qr-login-status").textContent = "Në pritje të miratimit...";
      document.getElementById("qr-login-box").classList.remove("hidden");
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("btn-qr-check").addEventListener("click", async () => {
    if (!latestLoginQrToken) {
      showAlert("Gjeneroni fillimisht një token QR.", true);
      return;
    }
    try {
      const res = await fetch("/api/auth/qr/exchange", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ qr_token: latestLoginQrToken }),
      });
      const data = await res.json();
      if (res.status === 202) {
        document.getElementById("qr-login-status").textContent = data.message || "Në pritje...";
        return;
      }
      if (!res.ok) {
        throw new Error(data.error || "Gabim në verifikimin QR.");
      }
      currentUser = data.user;
      updateRoleVisibility(currentUser);
      showAlert(`Kyçja me QR u krye për ${currentUser.full_name}.`);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("qr-approve-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const data = await apiFetch("/api/auth/qr/approve", {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(fd.entries())),
      });
      e.target.reset();
      showAlert(data.message);
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("attendance-session-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const payload = Object.fromEntries(fd.entries());
      if (!payload.subject_id) delete payload.subject_id;
      const data = await apiFetch("/api/attendance/qr/session", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      document.getElementById("att-qr-token").textContent = data.attendance_qr_token;
      document.getElementById("att-qr-expiry").textContent = data.expires_at;
      document.getElementById("att-qr-result").classList.remove("hidden");
      showAlert("Sesioni QR i prezencës u krijua.");
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("manual-attendance-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const data = await apiFetch("/api/attendance/manual", {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(fd.entries())),
      });
      e.target.reset();
      if (attManualDate) attManualDate.value = todayStr;
      showAlert(data.message);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("qr-checkin-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const data = await apiFetch("/api/attendance/qr/check-in", {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(fd.entries())),
      });
      e.target.reset();
      showAlert(data.message);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("grade-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const data = await apiFetch("/api/grades", {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(fd.entries())),
      });
      e.target.reset();
      showAlert(data.message);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("cancellation-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const payload = Object.fromEntries(fd.entries());
      if (!payload.subject_id) delete payload.subject_id;
      const data = await apiFetch("/api/cancellations", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      e.target.reset();
      showAlert(data.message);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("syllabus-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const payload = Object.fromEntries(fd.entries());
      if (!payload.class_id) delete payload.class_id;
      const data = await apiFetch("/api/syllabi", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      e.target.reset();
      showAlert(data.message);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("admin-class-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const data = await apiFetch("/api/admin/classes", {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(fd.entries())),
      });
      e.target.reset();
      e.target.elements.academic_year.value = "2026-2027";
      showAlert(data.message);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("admin-subject-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const data = await apiFetch("/api/admin/subjects", {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(fd.entries())),
      });
      e.target.reset();
      showAlert(data.message);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("admin-student-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const payload = Object.fromEntries(fd.entries());
      if (!payload.class_id) delete payload.class_id;
      if (!payload.user_id) {
        showAlert("Zgjidhni ID-në e llogarisë së nxënësit.", true);
        return;
      }
      const data = await apiFetch("/api/admin/students", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      e.target.reset();
      showAlert(data.message);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("parent-link-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const data = await apiFetch("/api/admin/parent-links", {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(fd.entries())),
      });
      e.target.reset();
      showAlert(data.message);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("calendar-event-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const data = await apiFetch("/api/admin/calendar-events", {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(fd.entries())),
      });
      e.target.reset();
      showAlert(data.message);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("schedule-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const data = await apiFetch("/api/admin/schedules", {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(fd.entries())),
      });
      e.target.reset();
      showAlert(data.message);
      await loadAdminData();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("signature-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const fd = new FormData(e.target);
      const data = await apiFetch("/api/signatures", {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(fd.entries())),
      });
      e.target.reset();
      showAlert(data.message);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("homework-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const payload = Object.fromEntries(new FormData(e.target).entries());
      const data = await apiFetch("/api/homework", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      e.target.reset();
      if (homeworkDueDate) homeworkDueDate.value = todayStr;
      showAlert(data.message);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("homework-submit-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      hideAlert();
      const payload = Object.fromEntries(new FormData(e.target).entries());
      const assignmentId = payload.assignment_id;
      delete payload.assignment_id;
      const data = await apiFetch(`/api/homework/${assignmentId}/submit`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      e.target.reset();
      showAlert(data.message);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("homework-submissions-tbody").addEventListener("click", async (event) => {
    const button = event.target.closest("[data-grade-submission]");
    if (!button) return;

    const submissionId = button.dataset.gradeSubmission;
    const score = document.querySelector(`[data-submission-score="${submissionId}"]`)?.value;
    const teacherFeedback = document.querySelector(`[data-submission-feedback="${submissionId}"]`)?.value;
    try {
      hideAlert();
      const data = await apiFetch(`/api/homework/submissions/${submissionId}/grade`, {
        method: "PATCH",
        body: JSON.stringify({ score, teacher_feedback: teacherFeedback }),
      });
      showAlert(data.message);
      await refreshAll();
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("btn-refresh-homework").addEventListener("click", async () => {
    try {
      await loadHomework();
      showAlert("Detyrat u rifreskuan.");
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("btn-refresh-notifications").addEventListener("click", async () => {
    try {
      await loadNotifications();
      showAlert("Njoftimet u rifreskuan.");
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  document.getElementById("btn-refresh-overview").addEventListener("click", async () => {
    try {
      await refreshAll();
      showAlert("Pasqyra u rifreskua.");
    } catch (err) {
      showAlert(err.message, true);
    }
  });

  ["admin-user-search", "admin-user-role-filter", "admin-user-status-filter"].forEach((id) => {
    const control = document.getElementById(id);
    if (control) {
      control.addEventListener(id === "admin-user-search" ? "input" : "change", () => {
        if (window.renderAdminUsers) window.renderAdminUsers();
      });
    }
  });

  initSession();
});