"use strict";

// Select2 city dropdown spans from the start of the city field to the end of the keyword field.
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

// Regular keyword dropdown also spans from the start of the city field to the end of the keyword field.
htmx.onLoad(function() {
  const cityInput = document.querySelector('#id_services_loc');
  const mdUp = window.matchMedia('(min-width: 768px)');
  const left = cityInput.getBoundingClientRect().left;
  const searchKeywordInput = document.querySelector('#id_services_keyword');
  const searchKeywordWrapper = searchKeywordInput.parentElement;
  const menu = searchKeywordWrapper.querySelector('.dropdown-menu');
  const grid = searchKeywordInput.closest('.c-search__bar__grid');
  menu.style.left = `${left - grid.getBoundingClientRect().left}px`;
  menu.style.width = `${searchKeywordInput.getBoundingClientRect().right - left}px`;
});
