# Review a 3D-printable model

The first image is the reference image of one part of a toy playset. The other images are renders of the 3D model that the buyer will print (front, left, back, top). The model has one gray color, so judge only the shape. Do not judge the color.

## Reject the model if one or more of these conditions is true

- You cannot recognize the object of the reference image in the model.
- Limbs or heads are missing, or there are extra limbs or heads.
- Parts are fused together or broken off.
- The model contains more than one copy of the object (for example two animals fused side by side), or other objects of the scene that are not part of this object.
- There are large blobs or garbage geometry.
- The part is a figure and it cannot stand.

Do not reject the model for a different color or for the loss of small details. In all other cases, approve the model.

## Output

Return ONLY one JSON object, with no other text. In `notes`, write one or two concrete sentences about what is correct or wrong in the shape:

{"verdict": "APPROVED", "notes": "The husky has 4 legs, a head and a curled tail, and stands on a flat base."}

`verdict` is `APPROVED` or `REJECTED`.
