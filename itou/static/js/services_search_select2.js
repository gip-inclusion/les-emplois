"use strict";

// Dropdown span from the start of the city field to the end of the keyword field.
function alignServiceSearchDropdown(select) {
  const form = $(select.form);
  const ownContainer = $(select).data("select2").$container[0];
  const cityContainer = form.find("[data-service-search-city]").data("select2").$container[0];
  const keywordContainer = form.find("#id_services_keyword")[0];
  const dropdown = $(select).data("select2").$dropdown.find(".select2-dropdown")[0];
  const left = cityContainer.getBoundingClientRect().left;
  dropdown.style.marginLeft = `${left - ownContainer.getBoundingClientRect().left}px`;
  dropdown.style.minWidth = `${keywordContainer.getBoundingClientRect().right - left}px`;
}

const serviceSearchSelects = "[data-service-search-city]";
$(document).on("select2:open", serviceSearchSelects, function () {
  alignServiceSearchDropdown(this);
  $(window).on("resize.serviceSearchDropdown", () => alignServiceSearchDropdown(this));
});
$(document).on("select2:close", serviceSearchSelects, function () {
  $(window).off("resize.serviceSearchDropdown");
});


htmx.onLoad(function searchKeywordMenu() {
  const searchKeywordInput = document.querySelector('#id_services_keyword');
  const searchKeywordWrapper = searchKeywordInput.parentElement;
  const menu = searchKeywordWrapper.querySelector('.dropdown-menu');
  const cityInput = document.querySelector('#id_services_city');
  const grid = searchKeywordInput.closest('.c-search__bar__grid');

  const mdUp = window.matchMedia('(min-width: 768px)');
  const isHomePage = document.querySelector('.p-home') !== null;

  // Spans from the start of the city field to the end of the keyword field.
  function alignMenu() {
    if (!isHomePage || !mdUp.matches) {
      menu.style.left = '';
      menu.style.width = '';
      return;
    }
    const left = cityInput.getBoundingClientRect().left;
    menu.style.left = `${left - grid.getBoundingClientRect().left}px`;
    menu.style.width = `${searchKeywordInput.getBoundingClientRect().right - left}px`;
  }

  searchKeywordInput.addEventListener('focus', function () {
    alignMenu();
    menu.classList.add('show');
  });

  window.addEventListener('resize', function () {
    if (menu.classList.contains('show')) {
      alignMenu();
    }
  });

  searchKeywordInput.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      menu.classList.remove('show');
    }
  });

  // A label is not focusable: pressing it would move focus to a focusable ancestor outside the menu and close it.
  menu.addEventListener('mousedown', function (e) {
    e.preventDefault();
  });

  searchKeywordWrapper.addEventListener('focusout', function (e) {
    if (e.relatedTarget && !searchKeywordWrapper.contains(e.relatedTarget)) {
      menu.classList.remove('show');
    }
  });

  document.addEventListener('click', function (e) {
    if (!searchKeywordWrapper.contains(e.target)) {
      menu.classList.remove('show');
    }
  });
});

htmx.onLoad(function thematicFilterIndeterminate() {
  const categoryCheckboxes = document.querySelector('[id^=id_category_]');
  const allThematicCheckboxes = document.querySelectorAll('[id^=id_thematic_]');

  function updateCategoryCheckboxes(categoryId) {
    const categoryCheckbox = document.querySelector(`#id_category_${categoryId}`);
    const categoryThematicsCheckboxes = document.querySelectorAll(`[id^=id_thematic_${categoryId}_]`);

    const checkedCount = Array.from(categoryThematicsCheckboxes).filter((checkbox) => checkbox.checked).length;
    categoryCheckbox.checked = checkedCount === categoryThematicsCheckboxes.length;
    categoryCheckbox.indeterminate = checkedCount > 0 && checkedCount < categoryThematicsCheckboxes.length;
  }

  allThematicCheckboxes.forEach((checkbox) => checkbox.addEventListener('change', (event) => {
    const categoryId = event.target.id.match(/id_thematic_(\d+)_/)[1];
    updateCategoryCheckboxes(categoryId);
  }));

  categoryCheckboxes.addEventListener('change', function (event) {
    const categoryId = event.target.id.match(/id_category_(\d+)/)[1];
    const categoryThematicsCheckboxes = document.querySelectorAll(`[id^=id_thematic_${categoryId}_]`);

    categoryThematicsCheckboxes.forEach((checkbox) => {
      checkbox.checked = event.target.checked;
    });
    updateCategoryCheckboxes(categoryId);
  });
});
