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
});
