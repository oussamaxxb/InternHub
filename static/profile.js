function switchTab(btn, id) {
  document
    .querySelectorAll(".ptab")
    .forEach((t) => t.classList.remove("active"));
  btn.classList.add("active");
  document
    .querySelectorAll(".tab-content")
    .forEach((c) => (c.style.display = "none"));
  document.getElementById("tab-" + id).style.display = "";
}

function switchSid(element) {
  const items = document.querySelectorAll(".sb-item");
  items.forEach((item) => item.classList.remove("active"));
  element.classList.add("active");
}

document.addEventListener("DOMContentLoaded", function () {
  // 1. الحصول على رابط الصفحة الحالي
  const currentPath = window.location.pathname;

  // 2. تحديد جميع الروابط في القائمة الجانبية
  const navLinks = document.querySelectorAll(".sb-item");

  navLinks.forEach((link) => {
    // إزالة أي كلاس active موجود مسبقاً (لتنظيف الحالة الابتدائية)
    link.classList.remove("active");

    // 3. مقارنة رابط الزر بالرابط الحالي في المتصفح
    const linkPath = link.getAttribute("href");

    // إذا كان الرابط في الزر يتطابق مع نهاية رابط المتصفح
    if (currentPath.includes(linkPath) && linkPath !== "#") {
      link.classList.add("active");
    }
  });
});
