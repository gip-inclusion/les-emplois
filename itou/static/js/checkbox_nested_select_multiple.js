"use strict"
htmx.onLoad(function (target) {
  const categoryCheckboxes = target.querySelectorAll('[id^=nested-check-id-group-]');
  const allItemsCheckboxes = target.querySelectorAll('[id^=nested-check-id-item-]');

  function updateCategoryCheckboxes(categoryId) {
    const categoryCheckbox = document.querySelector(`#nested-check-id-group-${categoryId}`);
    const categoryItemsCheckboxes = document.querySelectorAll(`[id^=nested-check-id-item-${categoryId}-]`);

    const checkedCount = Array.from(categoryItemsCheckboxes).filter((checkbox) => checkbox.checked).length;
    categoryCheckbox.checked = checkedCount === categoryItemsCheckboxes.length;
    categoryCheckbox.indeterminate = checkedCount > 0 && checkedCount < categoryItemsCheckboxes.length;
  }

  // Update category checkboxes after the page is loaded
  categoryCheckboxes.forEach((checkbox) => {
    const categoryId = checkbox.id.match(/nested-check-id-group-(\d+)/)[1];
    updateCategoryCheckboxes(categoryId);
  });

  // Update category checkbox on a click on a thematic checkbox
  allItemsCheckboxes.forEach((checkbox) => checkbox.addEventListener('change', (event) => {
    const categoryId = event.target.id.match(/nested-check-id-item-(\d+)-/)[1];
    updateCategoryCheckboxes(categoryId);
  }));


  // Update items checkboxes on a click on a category checkbox
  categoryCheckboxes.forEach((categoryCheckbox) => categoryCheckbox.addEventListener('change', (event) => {
    const categoryId = event.target.id.match(/nested-check-id-group-(\d+)/)[1];
    const categoryItemsCheckboxes = document.querySelectorAll(`[id^=nested-check-id-item-${categoryId}-]`);

    categoryItemsCheckboxes.forEach((checkbox) => {
      checkbox.checked = event.target.checked;
    });
    updateCategoryCheckboxes(categoryId);
  }));

});
