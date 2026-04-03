# Artifacts Folder

Place the trained model files for the Parkinson's predictor in this folder before deploying.

Expected files include:

- `pipeline_config.joblib`
- `model_*.joblib`
- `meta_learner.joblib` or `best_model.pkl`
- `best_dl_model.keras`
- `optimal_threshold.json`
- `shap_top_features.json`

The backend will look here first when `MODEL_ARTIFACTS_PATH` is set to `./artifacts`.