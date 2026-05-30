function toggleSave(btn) {
  btn.classList.toggle("saved");
  const svg = btn.querySelector("svg");
  if (btn.classList.contains("saved")) {
    svg.setAttribute("fill", "var(--gold)");
    svg.setAttribute("stroke", "var(--gold)");
  } else {
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
  }
}

function toggleChip(chip) {
  document
    .querySelectorAll(".chip")
    .forEach((c) => c.classList.remove("active"));
  chip.classList.add("active");
}

function setView(mode, btn) {
  document
    .querySelectorAll(".view-btn")
    .forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  const grid = document.getElementById("offersGrid");
  if (mode === "list") {
    grid.style.gridTemplateColumns = "1fr";
  } else {
    grid.style.gridTemplateColumns = "1fr 1fr";
  }
}

// domain filter highlight
document.querySelectorAll(".domain-row").forEach((row) => {
  row.addEventListener("click", () => {
    document
      .querySelectorAll(".domain-row")
      .forEach((r) => r.classList.remove("active"));
    row.classList.add("active");
  });
});
