plugins {
    id("com.android.application")
}

android {
    namespace = "com.corridorx.app"
    compileSdk = 37
    buildToolsVersion = "36.0.0"

    defaultConfig {
        applicationId = "com.corridorx.app"
        minSdk = 24
        targetSdk = 36
        versionCode = 1
        versionName = "1.0.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    androidResources {
        noCompress += listOf("glb", "hdr", "json", "jpg", "png")
    }
}

val syncWebAssets = tasks.register<Sync>("syncWebAssets") {
    from(rootProject.file("../frontend/dist"))
    into(layout.projectDirectory.dir("src/main/assets/www"))
    doFirst {
        val distDir = rootProject.file("../frontend/dist")
        if (!distDir.exists() || !distDir.resolve("index.html").exists()) {
            throw GradleException(
                "frontend/dist not found. Run 'npm run build' inside ../frontend first."
            )
        }
    }
}

tasks.named("preBuild") {
    dependsOn(syncWebAssets)
}
