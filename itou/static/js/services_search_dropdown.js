"use strict";

htmx.onLoad(function searchKeywordMenu(target) {
  const searchKeywordInput = target.querySelector('#id_services_keyword');
  if (searchKeywordInput) {
    const searchKeywordWrapper = searchKeywordInput.parentElement;
    // Why: htmx replaces the menu each time the keyword changes, a reference to it would become stale.
    const getMenu = () => searchKeywordWrapper.querySelector('.dropdown-menu');

    searchKeywordInput.addEventListener('focus', function () {
      getMenu().classList.add('show');
    });

    // Why: the needs checked for a keyword must not filter the results of another one.
    searchKeywordInput.addEventListener('input', function () {
      document.querySelectorAll('input[name=thematics]:checked').forEach((input) => {
        input.checked = false;
        input.dispatchEvent(new Event('change'));
      });
    });

    searchKeywordInput.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        getMenu().classList.remove('show');
      }
    });

    // A label is not focusable: pressing it would move focus to a focusable ancestor outside the menu and close it.
    searchKeywordWrapper.addEventListener('mousedown', function (e) {
      if (e.target.closest('.dropdown-menu')) {
        e.preventDefault();
      }
    });

    searchKeywordWrapper.addEventListener('focusout', function (e) {
      if (e.relatedTarget && !searchKeywordWrapper.contains(e.relatedTarget)) {
        getMenu().classList.remove('show');
      }
    });

    document.addEventListener('click', function (e) {
      if (!searchKeywordWrapper.contains(e.target)) {
        getMenu().classList.remove('show');
      }
    });
  }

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

function copyThematics(tree) {
  tree.querySelectorAll("input[name=thematics]").forEach((source) => {
    document.querySelectorAll(`input[name=thematics][value="${source.value}"]`).forEach((input) => {
      if (input.checked !== source.checked) {
        input.checked = source.checked;
        // Why: the event does not bubble, it updates the category checkbox without submitting the filters form.
        input.dispatchEvent(new Event("change"));
      }
    });
  });
}

// The suggestions menu and the thematics filter both send "thematics": the one not being used follows the other.
document.addEventListener("change", function syncThematics(event) {
  const tree = event.target.closest("#keyword-dropdown, #services-thematics-filter");
  if (tree) {
    copyThematics(tree);
  }
});

// The panel is only applied on submit. Capture phase: the menu must be up to date before htmx reads it.
document.addEventListener("submit", function syncPanelThematics(event) {
  if (event.target.id === "filters_panel_form") {
    copyThematics(event.target);
  }
}, true);
