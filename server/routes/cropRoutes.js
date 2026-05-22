const express = require('express');
const router = express.Router();
const { getCrops, getCropById, createCrop, updateCrop, deleteCrop } = require('../controllers/cropController');
const { protect, admin } = require('../middleware/authMiddleware');
const { validateCrop } = require('../middleware/validationMiddleware');
const { uploadImage } = require('../middleware/uploadMiddleware');

router.route('/')
  .get(getCrops)
  .post(protect, admin, uploadImage.single('image'), validateCrop, createCrop);

router.route('/:id')
  .get(getCropById)
  .put(protect, admin, uploadImage.single('image'), validateCrop, updateCrop)
  .delete(protect, admin, deleteCrop);

module.exports = router;
