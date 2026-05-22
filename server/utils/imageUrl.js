const buildImageUrl = (req, fileName) => `${req.protocol}://${req.get('host')}/uploads/${fileName}`;

module.exports = { buildImageUrl };
