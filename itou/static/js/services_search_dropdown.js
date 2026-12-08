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
});

