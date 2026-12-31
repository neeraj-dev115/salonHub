document.addEventListener("DOMContentLoaded", () => {
  // Mobile navbar toggle
  const navToggle = document.querySelector("[data-nav-toggle]");
  const navbar = document.querySelector(".navbar");
  if (navToggle && navbar) {
    navToggle.addEventListener("click", () => {
      navbar.classList.toggle("open");
    });
  }

  // Flash close buttons + gentle auto-dismiss
  document.querySelectorAll(".flash").forEach((el) => {
    const btn = el.querySelector(".flash-close");
    if (btn) {
      btn.addEventListener("click", () => el.remove());
    }
    setTimeout(() => {
      if (el.parentNode) {
        el.style.transition = "opacity 0.35s ease";
        el.style.opacity = "0";
        setTimeout(() => el.remove(), 350);
      }
    }, 6000);
  });

  // Demo credential quick-fill on login page
  document.querySelectorAll("[data-demo-email]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const emailInput = document.querySelector("#email");
      const passwordInput = document.querySelector("#password");
      if (emailInput && passwordInput) {
        emailInput.value = btn.dataset.demoEmail;
        passwordInput.value = btn.dataset.demoPassword;
      }
    });
  });

  // Dashboard tabs
  document.querySelectorAll("[data-tab-group]").forEach((group) => {
    const buttons = group.querySelectorAll("[data-tab]");
    const panels = document.querySelectorAll(`[data-tab-panel-group="${group.dataset.tabGroup}"]`);
    buttons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.dataset.tab;
        buttons.forEach((b) => b.classList.toggle("active", b === btn));
        panels.forEach((p) => p.classList.toggle("active", p.dataset.tabPanel === target));
      });
    });
  });

  // Modal open/close
  document.querySelectorAll("[data-modal-open]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const modal = document.getElementById(btn.dataset.modalOpen);
      if (modal) modal.classList.add("open");
    });
  });

  document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop || e.target.closest("[data-modal-close]")) {
        backdrop.classList.remove("open");
      }
    });
  });

  // Confirmation dialogs for destructive actions
  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      if (!window.confirm(form.dataset.confirm)) {
        e.preventDefault();
      }
    });
  });

  // Booking page interactive summary & live slot loader
  const bookingForm = document.getElementById("booking-form");
  if (bookingForm) {
    const salonId = bookingForm.dataset.salonId;
    const serviceSelect = document.getElementById("service_id");
    const dateInput = document.getElementById("booking_date");
    const timeInput = document.getElementById("booking_time");
    const slotContainer = document.getElementById("slot-grid");
    const summaryService = document.getElementById("summary-service");
    const summaryDuration = document.getElementById("summary-duration");
    const summaryDate = document.getElementById("summary-date");
    const summaryTime = document.getElementById("summary-time");
    const summaryTotal = document.getElementById("summary-total");
    const submitBtn = document.getElementById("booking-submit");

    const formatCurrency = (val) => `₹${Number(val || 0).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;

    const formatReadableDate = (iso) => {
      if (!iso) return "—";
      const [y, m, d] = iso.split("-").map(Number);
      if (!y || !m || !d) return iso;
      return new Date(y, m - 1, d).toLocaleDateString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
      });
    };

    const updateSummary = () => {
      if (serviceSelect) {
        const opt = serviceSelect.options[serviceSelect.selectedIndex];
        if (opt) {
          summaryService.textContent = opt.dataset.name || opt.textContent;
          summaryDuration.textContent = `${opt.dataset.duration || "—"} min`;
          summaryTotal.textContent = formatCurrency(opt.dataset.price);
        }
      }
      if (dateInput) summaryDate.textContent = formatReadableDate(dateInput.value);
      const activeSlot = slotContainer ? slotContainer.querySelector(".slot-btn.selected") : null;
      summaryTime.textContent = activeSlot ? activeSlot.textContent.trim() : "Select a time";
      if (submitBtn) submitBtn.disabled = !timeInput.value;
    };

    const bindSlotButtons = () => {
      if (!slotContainer) return;
      slotContainer.querySelectorAll(".slot-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          if (btn.disabled) return;
          slotContainer.querySelectorAll(".slot-btn").forEach((b) => b.classList.remove("selected"));
          btn.classList.add("selected");
          timeInput.value = btn.dataset.slot;
          updateSummary();
        });
      });
    };

    const loadSlots = async () => {
      if (!dateInput || !slotContainer || !dateInput.value) return;
      slotContainer.innerHTML = `<p class="text-sm text-muted">Checking availability…</p>`;
      timeInput.value = "";
      updateSummary();
      try {
        const res = await fetch(`/api/slots/${salonId}?date=${encodeURIComponent(dateInput.value)}`);
        const data = await res.json();
        if (!res.ok || !Array.isArray(data.slots)) {
          slotContainer.innerHTML = `<p class="text-sm text-muted">Unable to load slots for this date.</p>`;
          return;
        }
        if (data.slots.length === 0) {
          slotContainer.innerHTML = `<p class="text-sm text-muted">No slots available on this date.</p>`;
          return;
        }
        slotContainer.innerHTML = data.slots
          .map(
            (slot) =>
              `<button type="button" class="slot-btn" data-slot="${slot.value}" ${
                slot.booked ? "disabled title='Already booked'" : ""
              }>${slot.label}</button>`
          )
          .join("");
        bindSlotButtons();
      } catch (_err) {
        slotContainer.innerHTML = `<p class="text-sm text-muted">Could not refresh slots. Please reload.</p>`;
      }
    };

    if (serviceSelect) serviceSelect.addEventListener("change", updateSummary);
    if (dateInput) dateInput.addEventListener("change", loadSlots);
    bindSlotButtons();
    updateSummary();
  }
});
