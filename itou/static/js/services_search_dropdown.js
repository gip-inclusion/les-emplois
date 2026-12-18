"use strict";

htmx.onLoad(function searchKeywordMenu() {
  const searchKeywordInput = document.querySelector('#id_services_keyword');
  const searchKeywordWrapper = searchKeywordInput.parentElement;
  const menu = searchKeywordWrapper.querySelector('.dropdown-menu');
  const grid = searchKeywordInput.closest('.c-search__bar__grid');

  searchKeywordInput.addEventListener('focus', function () {
    menu.classList.add('show');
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

  // If all thematics get unchecked, check use_keyword checkbox.
  const allThematicsCheckboxes = document.querySelectorAll('[id^="nested-check-id-"]');
  const useKeywordCheckbox = document.querySelector('[id^="id_services_use_keyword"]');

  function updateUseKeywordCheckbox() {
    const allUnchecked = !Array.from(allThematicsCheckboxes).some(checkbox => checkbox.checked);
    if (useKeywordCheckbox && allUnchecked) {
      useKeywordCheckbox.checked = true;
    }
  };

  allThematicsCheckboxes.forEach(checkbox => {
    checkbox.addEventListener("change", () => {
      // Defer this check until `checkbox_nested_select_multiple` finishes.
      setTimeout(updateUseKeywordCheckbox, 0);
    });
  });

  updateUseKeywordCheckbox();
});
