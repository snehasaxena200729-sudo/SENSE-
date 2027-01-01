// A tiny app for a phone whose own install screen refuses SENSE: it checks the file, installs it and shows the reason.
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "app.sense.installer"
    compileSdk = 36
    defaultConfig {
        applicationId = "app.sense.installer"
        minSdk = 26
        targetSdk = 36
        versionCode = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        versionName = "1.$versionCode"
        // the SENSE file it was built together with
        buildConfigField("String", "SENSE_SHA256", "\"${findProperty("senseSha256") ?: ""}\"")
        buildConfigField("long", "SENSE_BYTES", "${findProperty("senseBytes") ?: 0}L")
        buildConfigField("String", "SENSE_NAME", "\"${findProperty("senseName") ?: ""}\"")
    }
    val key = File(System.getProperty("user.home"), ".android/debug.keystore")
    if (key.exists()) signingConfigs.getByName("debug") { storeFile = key }
    buildFeatures { buildConfig = true }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}
