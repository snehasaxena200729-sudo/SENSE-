plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

// SENSE's own Python, copied from the repository, so the app runs the same code as the computer.
val sensePython = layout.buildDirectory.dir("sense-python")
val copySensePython by tasks.registering(Sync::class) {
    from(rootDir.parentFile) {
        include("*.py")
        listOf("changes", "diary", "guardian", "interactive", "lostfound", "mapping", "ocr", "personal",
               "portal", "reminders", "sos", "upi", "whereabouts").forEach { include("$it/**") }
        exclude("**/__pycache__/**", "mapping/home_layout*/**", "mapping/*.local.json", "**/*.db*")
    }
    into(sensePython)
}

android {
    namespace = "app.sense"
    compileSdk = 36

    defaultConfig {
        // Not "app.sense": versions up to 1.2 had other signatures, and Android refuses this one while anything of them
        // is left on the phone.
        applicationId = "app.sense.phone"
        minSdk = 26
        targetSdk = 36
        versionCode = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        versionName = "1.4.$versionCode"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        // arm64-v8a = phones. The CI emulator is a PC, so it adds x86_64.
        ndk { abiFilters += (findProperty("abis") as String? ?: "arm64-v8a").split(",") }
    }
    // Android installs a new version over the old one only if both carry the same signature. Without this line Gradle
    // may look for the key in another folder ($XDG_CONFIG_HOME) and make a new one for each build.
    val key = File(System.getProperty("user.home"), ".android/debug.keystore")
    if (key.exists()) signingConfigs.getByName("debug") { storeFile = key }
    buildFeatures { buildConfig = true }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    // 32-bit PCs, which the app is not built for: two libraries bring the same file, and that stops the build
    packaging { jniLibs { excludes += "lib/x86/**" } }
}

chaquopy {
    defaultConfig {
        version = "3.10"          // the newest Python with an official OpenCV build for Android
        pip {
            install("numpy")
            install("opencv-python")
        }
        // these read files next to their code
        extractPackages("mapping", "upi", "ocr", "diary", "lostfound", "whereabouts", "changes", "reminders",
                        "guardian", "portal", "personal", "sos")
    }
    sourceSets {
        getByName("main") { srcDir(sensePython) }
    }
}
tasks.matching { it.name.contains("PythonSources") }.configureEach { dependsOn(copySensePython) }

dependencies {
    val camerax = "1.5.0"
    implementation("androidx.core:core-ktx:1.17.0")
    implementation("androidx.appcompat:appcompat:1.7.1")
    implementation("androidx.camera:camera-camera2:$camerax")
    implementation("androidx.camera:camera-lifecycle:$camerax")
    implementation("androidx.camera:camera-view:$camerax")
    implementation("androidx.lifecycle:lifecycle-service:2.9.4")
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.32.0")
    implementation("org.tensorflow:tensorflow-lite:2.17.0")
    implementation("org.tensorflow:tensorflow-lite-gpu:2.17.0")
    implementation("org.tensorflow:tensorflow-lite-gpu-api:2.17.0")
    implementation(files("libs/sherpa-onnx.aar"))          // speech recognition, put there by tools/export_phone_models.py
    implementation("cz.adaptech.tesseract4android:tesseract4android:4.9.0")

    androidTestImplementation("androidx.test.ext:junit:1.3.0")
    androidTestImplementation("androidx.test:runner:1.7.0")
    androidTestImplementation("androidx.test:rules:1.7.0")
    androidTestImplementation("androidx.test:core:1.7.0")
}
